"""Assemble five reviewed member bundles into the shared manual M3 split."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .contracts import normalize_arxiv_id
from .loading import iter_bibtex_records_from_file
from .official_split import LABEL_FIELDS, MANIFEST_FIELDS, _validate_manual_quota, _write

ROOT = Path(__file__).resolve().parents[2]


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def assemble_manual(
    data_root: Path,
    selection_root: Path,
    labeling_root: Path,
    output_root: Path,
    member_ranges: Path = ROOT / "input/member_ranges.csv",
) -> dict[str, object]:
    manual_manifest = []
    spare_manifest = []
    manual_labels = []
    all_labels = []
    seen_papers = set()
    for member in _read(member_ranges):
        member_id, range_id = member["member_id"], member["range_id"]
        assignment_path = (
            selection_root / range_id / f"manual_publication_assignment_{member_id}.csv"
        )
        labels_path = labeling_root / range_id / "labels_final.csv"
        assignment = _read(assignment_path)
        if len(assignment) != 6:
            raise ValueError(f"{range_id}: need five official publications and one spare")
        papers = {}
        for row in assignment:
            paper = normalize_arxiv_id(row["arxiv_id"])
            if (
                paper is None
                or paper in seen_papers
                or row["member_id"] != member_id
                or row["range_id"] != range_id
                or row["label_source"] != "manual"
                or row["partition"] not in {"train", "valid", "test", "spare"}
            ):
                raise ValueError(f"{range_id}: invalid or duplicate assignment: {row}")
            seen_papers.add(paper)
            papers[paper] = row
        official = [row for row in assignment if row["partition"] != "spare"]
        spares = [row for row in assignment if row["partition"] == "spare"]
        if len(official) != 5 or len(spares) != 1:
            raise ValueError(f"{range_id}: need five official publications and one spare")

        expected = {
            (record.arxiv_id, record.citation_key)
            for record in iter_bibtex_records_from_file(
                data_root / "m2" / range_id / "bibtex.jsonl"
            )
            if record.arxiv_id in papers
        }
        reviewed = _read(labels_path)
        keys = [(normalize_arxiv_id(row["arxiv_id"]), row["citation_key"]) for row in reviewed]
        if len(keys) != len(set(keys)) or set(keys) != expected:
            raise ValueError(f"{range_id}: labels_final does not cover assignment BibTeX entries")
        for row in reviewed:
            paper = normalize_arxiv_id(row["arxiv_id"])
            assignment_row = papers[paper]
            groundtruth = normalize_arxiv_id(row["groundtruth_arxiv_id"])
            if (
                row["label_source"] != "manual"
                or row["status"] not in {"match", "no_match"}
                or (row["status"] == "match") != (groundtruth is not None)
                or not row["annotator"]
            ):
                raise ValueError(f"{range_id}: invalid final label: {paper}/{row['citation_key']}")
            if assignment_row["partition"] in {"valid", "test"} and (
                not row["reviewer"] or row["reviewer"] == row["annotator"]
            ):
                raise ValueError(f"{range_id}: missing independent review: {paper}/{row['citation_key']}")
            combined = {
                **row,
                "arxiv_id": paper,
                "groundtruth_arxiv_id": groundtruth or "",
                "member_id": member_id,
                "range_id": range_id,
                "partition": assignment_row["partition"],
            }
            all_labels.append(combined)
            if assignment_row["partition"] != "spare":
                manual_labels.append(combined)
        manual_manifest.extend(
            {field: row[field] for field in MANIFEST_FIELDS} for row in official
        )
        spare_manifest.extend(
            {field: row[field] for field in MANIFEST_FIELDS} for row in spares
        )

    quota = _validate_manual_quota(manual_manifest, manual_labels)
    _write(output_root / "manifests/partition_manifest.csv", MANIFEST_FIELDS, manual_manifest)
    _write(output_root / "manifests/spare_manifest.csv", MANIFEST_FIELDS, spare_manifest)
    _write(output_root / "labels/manual/labels_manual_modeling.csv", LABEL_FIELDS, manual_labels)
    _write(output_root / "labels/manual/labels_manual_all.csv", LABEL_FIELDS, all_labels)
    report = {
        "manual_publications": len(manual_manifest),
        "spare_publications": len(spare_manifest),
        "manual_entries": len(manual_labels),
        "manual_quota": quota,
    }
    report_path = output_root / "labels/manual/assembly_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT.parent / "data")
    parser.add_argument("--selection-root", type=Path, required=True)
    parser.add_argument("--labeling-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path)
    args = parser.parse_args()
    output = args.output_root or args.data_root / "m3"
    print(json.dumps(
        assemble_manual(args.data_root, args.selection_root, args.labeling_root, output),
        indent=2,
    ))


if __name__ == "__main__":
    main()
