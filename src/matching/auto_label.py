"""Automatically label assigned publications outside the manual pool."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import defaultdict
from collections.abc import Set as AbstractSet
from functools import lru_cache
from pathlib import Path

from .contracts import BibtexRecord, LabelRecord, ReferenceRecord, normalize_arxiv_id
from .cleaning import CLEANING_POLICY_VERSION, normalize_match_author, normalize_match_text
from .features import FEATURE_SCHEMA_VERSION
from .loading import iter_bibtex_records_from_file, iter_jsonl_rows
from .pipeline import load_partition_manifest
from .ranking import rule_based_score

ROOT = Path(__file__).resolve().parents[2]
LABEL_FIELDS = (
    "arxiv_id",
    "citation_key",
    "groundtruth_arxiv_id",
    "label_source",
    "status",
    "member_id",
    "range_id",
    "partition",
)
MANIFEST_FIELDS = ("arxiv_id", "member_id", "range_id", "partition", "label_source")


def _manual_ids(data_root: Path) -> set[str]:
    m3 = data_root / "m3"
    manual = set(load_partition_manifest(m3 / "manifests/partition_manifest.csv"))
    spare_manifest = m3 / "manifests/spare_manifest.csv"
    if spare_manifest.is_file():
        with spare_manifest.open(newline="", encoding="utf-8-sig") as handle:
            manual.update(
                normalize_arxiv_id(row["arxiv_id"])
                for row in csv.DictReader(handle)
            )
    previous_official = m3 / "official/partition_manifest.csv"
    if previous_official.is_file():
        manual.update(
            paper for paper, row in load_partition_manifest(previous_official).items()
            if row.label_source.value == "manual"
        )
    for path in (m3 / "labeling").glob("range-*/labels_final.csv"):
        with path.open(newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                paper = normalize_arxiv_id(row["arxiv_id"])
                if paper:
                    manual.add(paper)
    return manual


@lru_cache(maxsize=65_536)
def _tokens(value: str | None) -> frozenset[str]:
    return frozenset(normalize_match_text(value).split())


@lru_cache(maxsize=65_536)
def _normalized_authors(authors: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(
        key for author in authors if (key := normalize_match_author(author))
    )


@lru_cache(maxsize=65_536)
def _author_keys(authors: tuple[str, ...]) -> frozenset[str]:
    return frozenset(_normalized_authors(authors))


def _similarity(left: AbstractSet[str], right: AbstractSet[str]) -> float:
    return len(left & right) / len(left | right) if left and right else 0.0


def _reference_quality(value: ReferenceRecord) -> tuple[int, int, str]:
    return (
        sum(
            bool(x)
            for x in (
                value.ref_title,
                value.ref_authors,
                value.ref_doi,
                value.ref_publication_year,
            )
        ),
        len(value.ref_title or ""),
        repr(value),
    )


def _score(bib: BibtexRecord, ref: ReferenceRecord) -> float:
    normalized_authors_b = _normalized_authors(bib.authors)
    normalized_authors_r = _normalized_authors(ref.ref_authors)
    authors_b = _author_keys(bib.authors)
    authors_r = _author_keys(ref.ref_authors)
    overlap = len(authors_b & authors_r)
    return rule_based_score(
        {
            "title_jaccard": _similarity(_tokens(bib.title), _tokens(ref.ref_title)),
            "author_jaccard": _similarity(authors_b, authors_r),
            "author_bib_coverage": overlap / len(authors_b)
            if authors_b and authors_r
            else 0.0,
            "first_author_match": int(bool(
                normalized_authors_b
                and normalized_authors_r
                and normalized_authors_b[0] == normalized_authors_r[0]
            )),
            "year_exact": int(
                bib.year is not None and bib.year == ref.ref_publication_year
            ),
            "doi_exact": int(bool(bib.doi and bib.doi == ref.ref_doi)),
        }
    )


def _references(path: Path, paper: str) -> list[ReferenceRecord]:
    if not path.is_file():
        raise FileNotFoundError(f"missing M1 reference file: {path}")
    document = json.loads(path.read_text(encoding="utf-8"))
    if normalize_arxiv_id(document["arxiv_id"]) != paper:
        raise ValueError(f"M1 publication mismatch: {path}")
    records: dict[str, ReferenceRecord] = {}
    for item in document["references"]:
        if not item.get("ref_arxiv_id"):
            continue
        record = ReferenceRecord(
            arxiv_id=paper,
            ref_arxiv_id=item["ref_arxiv_id"],
            ref_title=item.get("ref_title"),
            ref_authors=item.get("ref_authors"),
            ref_submission_date=item.get("ref_submission_date"),
            ref_s2_id=item.get("ref_s2_id"),
            ref_doi=item.get("ref_doi"),
            ref_publication_date=item.get("ref_publication_date"),
            ref_publication_year=item.get("ref_publication_year"),
            ref_venue=item.get("ref_venue"),
        )
        previous = records.get(record.ref_arxiv_id)
        if previous is None or _reference_quality(record) > _reference_quality(
            previous
        ):
            records[record.ref_arxiv_id] = record
    return [records[key] for key in sorted(records)]


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def auto_label(
    data_root: Path,
    output_dir: Path,
    *,
    threshold: float,
    seed: int = 42,
    fraction: float = 0.10,
    max_publications_per_member: int | None = None,
) -> dict[str, object]:
    """Select a reproducible pool and label every BibTeX entry within it."""
    if not 0 <= threshold <= 1 or not 0 < fraction <= 1:
        raise ValueError("threshold and fraction must lie in [0, 1]")
    if max_publications_per_member is not None and max_publications_per_member < 1:
        raise ValueError("max_publications_per_member must be positive")

    manual = _manual_ids(data_root)
    labels: list[dict[str, str]] = []
    assignments: list[dict[str, str]] = []
    by_member: dict[str, dict[str, int]] = {}
    publications_without_matches = 0
    with (ROOT / "input/member_ranges.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        members = list(csv.DictReader(handle))
    for member in members:
        member_id, range_id = member["member_id"], member["range_id"]
        paper_ids = {
            normalize_arxiv_id(line.strip())
            for line in (ROOT / f"input/member-paper-ids/{member_id}.txt")
            .read_text()
            .splitlines()
            if line.strip()
        }
        remaining = paper_ids - manual
        bibtex_path = data_root / "m2" / range_id / "bibtex.jsonl"
        eligible = set()
        for row in iter_jsonl_rows(bibtex_path):
            paper = normalize_arxiv_id(row["arxiv_id"])
            if paper in remaining:
                eligible.add(paper)
        count = math.ceil(fraction * len(remaining))
        if max_publications_per_member is not None:
            count = min(count, max_publications_per_member)
        if count > len(eligible):
            raise ValueError(
                f"{range_id}: need {count} publications, have {len(eligible)} M2 publications"
            )
        sampled = random.Random(f"{seed}:{range_id}").sample(sorted(eligible), count)
        selected = set(sampled)
        partitions = {
            paper: ("valid" if i == 0 else "test" if i == 1 else "train")
            for i, paper in enumerate(sampled)
        }
        bibtex: dict[str, list[BibtexRecord]] = defaultdict(list)
        for record in iter_bibtex_records_from_file(bibtex_path):
            if record.arxiv_id in selected:
                bibtex[record.arxiv_id].append(record)
        reference_paths = {}
        for path in (data_root / "m1" / range_id).glob("*/references.json"):
            paper = normalize_arxiv_id(path.parent.name.replace("-", ".", 1))
            if paper in selected:
                reference_paths[paper] = path
        if set(reference_paths) != selected:
            raise FileNotFoundError(
                f"{range_id}: missing M1 files for {sorted(selected - set(reference_paths))[:5]}"
            )

        counts = {"train": 0, "valid": 0, "test": 0}
        member_without_matches = 0
        for paper in sorted(selected):
            partition = partitions[paper]
            counts[partition] += 1
            assignments.append(
                {
                    "arxiv_id": paper,
                    "member_id": member_id,
                    "range_id": range_id,
                    "partition": partition,
                    "label_source": "automatic",
                }
            )
            refs = _references(reference_paths[paper], paper)
            paper_matches = 0
            for bib in bibtex[paper]:
                ranked = sorted(
                    ((_score(bib, ref), ref.ref_arxiv_id) for ref in refs),
                    key=lambda pair: (-pair[0], pair[1]),
                )
                best = ranked[0] if ranked else None
                label = LabelRecord(
                    arxiv_id=paper,
                    citation_key=bib.citation_key,
                    groundtruth_arxiv_id=best[1]
                    if best and best[0] >= threshold
                    else None,
                    label_source="automatic",
                    status="match" if best and best[0] >= threshold else "no_match",
                )
                paper_matches += label.status.value == "match"
                labels.append(
                    {
                        "arxiv_id": paper,
                        "citation_key": label.citation_key,
                        "groundtruth_arxiv_id": label.groundtruth_arxiv_id or "",
                        "label_source": "automatic",
                        "status": label.status.value,
                        "member_id": member_id,
                        "range_id": range_id,
                        "partition": partition,
                    }
                )
            if paper_matches == 0:
                member_without_matches += 1
                publications_without_matches += 1
        by_member[member_id] = {
            "remaining": len(remaining),
            "eligible": len(eligible),
            "publications_without_matches": member_without_matches,
            **counts,
        }

    _write_csv(output_dir / "labels_automatic.csv", LABEL_FIELDS, labels)
    _write_csv(
        output_dir / "partition_manifest_automatic.csv", MANIFEST_FIELDS, assignments
    )
    report = {
        "cleaning_policy_version": CLEANING_POLICY_VERSION,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "threshold": threshold,
        "seed": seed,
        "fraction": fraction,
        "publications": len(assignments),
        "publications_without_matches": publications_without_matches,
        "labels": len(labels),
        "matches": sum(row["status"] == "match" for row in labels),
        "by_member": by_member,
        "coverage_met": all(
            sum(counts[p] for p in ("train", "valid", "test"))
            >= math.ceil(fraction * counts["remaining"])
            for counts in by_member.values()
        ),
    }
    (output_dir / "auto_label_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT.parent / "data")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--threshold", type=float, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--fraction", type=float, default=0.10)
    parser.add_argument(
        "--max-publications-per-member",
        type=int,
        help="Smoke test only; does not satisfy coverage",
    )
    args = parser.parse_args()
    output = args.output_dir or args.data_root / "m3/labels/automatic"
    print(
        json.dumps(
            auto_label(
                args.data_root,
                output,
                threshold=args.threshold,
                seed=args.seed,
                fraction=args.fraction,
                max_publications_per_member=args.max_publications_per_member,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
