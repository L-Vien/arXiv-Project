"""Milestone 3 orchestration for input checks, features, and dry-run reporting."""

from __future__ import annotations

import argparse
import json
import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from .candidates import generate_candidate_pairs
from .cleaning import CLEANING_POLICY_VERSION
from .contracts import (
    BibtexRecord,
    FeatureRow,
    LabelRecord,
    LabelSource,
    Partition,
    PartitionRecord,
    ReferenceRecord,
    normalize_arxiv_id,
)
from .features import FEATURE_NAMES, FEATURE_SCHEMA_VERSION, FeatureBuilder
from .loading import (
    iter_bibtex_records_from_file,
    iter_matchable_reference_records_from_directory,
)

MANIFEST_COLUMNS = (
    "arxiv_id",
    "member_id",
    "range_id",
    "partition",
    "label_source",
)
LABEL_COLUMNS = (
    "arxiv_id",
    "citation_key",
    "groundtruth_arxiv_id",
    "label_source",
    "status",
)


@dataclass(frozen=True)
class RangeDryRun:
    """Counts for one range in the official manual modeling split."""

    range_id: str
    publications: int
    bibtex_records: int
    reference_records: int
    candidate_pairs: int
    labels: int
    labels_by_partition_status: dict[str, dict[str, int]]
    missing_bibtex_publications: tuple[str, ...]


@dataclass(frozen=True)
class DryRunReport:
    """Aggregated dry-run counts without writing feature artifacts."""

    ranges: tuple[RangeDryRun, ...]

    @property
    def total_publications(self) -> int:
        return sum(item.publications for item in self.ranges)

    @property
    def total_bibtex_records(self) -> int:
        return sum(item.bibtex_records for item in self.ranges)

    @property
    def total_reference_records(self) -> int:
        return sum(item.reference_records for item in self.ranges)

    @property
    def total_candidate_pairs(self) -> int:
        return sum(item.candidate_pairs for item in self.ranges)

    @property
    def labels_by_partition_status(self) -> dict[str, dict[str, int]]:
        result: dict[str, Counter[str]] = defaultdict(Counter)
        for item in self.ranges:
            for partition, statuses in item.labels_by_partition_status.items():
                result[partition].update(statuses)
        return {key: dict(value) for key, value in result.items()}

    def to_dict(self) -> dict[str, object]:
        return {
            "ranges": [asdict(item) for item in self.ranges],
            "totals": {
                "publications": self.total_publications,
                "bibtex_records": self.total_bibtex_records,
                "reference_records": self.total_reference_records,
                "candidate_pairs": self.total_candidate_pairs,
            },
        }

    def format_text(self) -> str:
        lines = ["M3 dry-run", "========="]
        for item in self.ranges:
            status_counts: Counter[str] = Counter()
            for statuses in item.labels_by_partition_status.values():
                status_counts.update(statuses)
            status = (
                ", ".join(
                    f"{key}={value}" for key, value in sorted(status_counts.items())
                )
                or "none"
            )
            missing = ", ".join(item.missing_bibtex_publications) or "none"
            lines.append(
                f"{item.range_id}: publications={item.publications} "
                f"bibtex={item.bibtex_records} references={item.reference_records} "
                f"candidates={item.candidate_pairs} labels={item.labels} "
                f"status=[{status}] missing_bibtex=[{missing}]"
            )
        lines.extend(
            [
                "--------",
                (
                    f"total: publications={self.total_publications} "
                    f"bibtex={self.total_bibtex_records} "
                    f"references={self.total_reference_records} "
                    f"candidates={self.total_candidate_pairs}"
                ),
            ]
        )
        return "\n".join(lines)


@dataclass(frozen=True)
class RangeFeatureBuild:
    """Feature generation counts and paths for one range."""

    range_id: str
    bibtex_records: int
    reference_records: int
    candidate_pairs: int
    feature_rows: int
    output_files: tuple[str, ...]


@dataclass(frozen=True)
class FeatureBuildReport:
    """Summary returned after writing label-free feature rows."""

    cleaning_policy_version: str
    feature_schema_version: str
    feature_names: tuple[str, ...]
    ranges: tuple[RangeFeatureBuild, ...]

    @property
    def total_feature_rows(self) -> int:
        return sum(item.feature_rows for item in self.ranges)

    def to_dict(self) -> dict[str, object]:
        return {
            "cleaning_policy_version": self.cleaning_policy_version,
            "feature_schema_version": self.feature_schema_version,
            "feature_names": list(self.feature_names),
            "ranges": [asdict(item) for item in self.ranges],
            "totals": {
                "feature_rows": self.total_feature_rows,
            },
        }

    def format_text(self) -> str:
        lines = [
            "M3 feature build",
            "================",
            f"cleaning={self.cleaning_policy_version}",
            f"schema={self.feature_schema_version} features={len(self.feature_names)}",
        ]
        for item in self.ranges:
            lines.append(
                f"{item.range_id}: bibtex={item.bibtex_records} "
                f"references={item.reference_records} "
                f"candidates={item.candidate_pairs} "
                f"feature_rows={item.feature_rows}"
            )
        lines.append(f"total feature_rows={self.total_feature_rows}")
        return "\n".join(lines)


def _read_table(path: Path, required: Iterable[str]) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"missing CSV file: {path}")
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = set(required) - set(table.columns)
    if missing:
        raise ValueError(f"{path} is missing columns: {sorted(missing)}")
    return table


def load_partition_manifest(path: str | Path) -> dict[str, PartitionRecord]:
    """Load the official train/valid/test publication manifest."""

    table = _read_table(Path(path), MANIFEST_COLUMNS)
    result: dict[str, PartitionRecord] = {}
    for row in table.to_dict("records"):
        arxiv_id = normalize_arxiv_id(row["arxiv_id"])
        if arxiv_id is None:
            raise ValueError("partition manifest contains a missing arxiv_id")
        if arxiv_id in result:
            raise ValueError(f"duplicate publication in partition manifest: {arxiv_id}")
        partition = Partition(row["partition"])
        result[arxiv_id] = PartitionRecord(
            arxiv_id=arxiv_id,
            member_id=row["member_id"],
            range_id=row["range_id"],
            partition=partition,
            label_source=LabelSource(row["label_source"]),
        )
    if not result:
        raise ValueError("partition manifest contains no official publications")
    return result


def load_manual_labels(
    path: str | Path,
    partition_manifest: dict[str, PartitionRecord],
) -> list[LabelRecord]:
    """Load labels and reject rows outside the official publication manifest."""

    table = _read_table(Path(path), LABEL_COLUMNS)
    labels: list[LabelRecord] = []
    seen: set[tuple[str, str]] = set()
    for row in table.to_dict("records"):
        arxiv_id = normalize_arxiv_id(row["arxiv_id"])
        if arxiv_id not in partition_manifest:
            raise ValueError(f"label refers to an unassigned publication: {arxiv_id}")
        key = (arxiv_id, row["citation_key"].strip())
        if key in seen:
            raise ValueError(f"duplicate label: {key}")
        seen.add(key)
        labels.append(
            LabelRecord(
                arxiv_id=arxiv_id,
                citation_key=row["citation_key"],
                groundtruth_arxiv_id=row["groundtruth_arxiv_id"] or None,
                label_source=row["label_source"],
                status=row["status"],
                annotator=row.get("annotator") or None,
                reviewer=row.get("reviewer") or None,
                confidence=row.get("confidence") or None,
                notes=row.get("notes") or None,
            )
        )
    return labels


def _selected_range_ids(
    partition_manifest: dict[str, PartitionRecord],
    requested: Sequence[str] | None,
) -> tuple[str, ...]:
    available = {record.range_id for record in partition_manifest.values()}
    if requested:
        unknown = set(requested) - available
        if unknown:
            raise ValueError(f"requested range is not in manifest: {sorted(unknown)}")
        return tuple(sorted(set(requested)))
    return tuple(sorted(available))


def _range_records(
    data_root: Path,
    range_id: str,
    publication_ids: set[str],
) -> tuple[list[BibtexRecord], list[ReferenceRecord]]:
    """Load only selected BibTeX/reference records for one range."""

    bibtex_path = data_root / "m2" / range_id / "bibtex.jsonl"
    corpus_path = data_root / "corpus" / range_id
    bibtex_records = [
        record
        for record in iter_bibtex_records_from_file(bibtex_path)
        if record.arxiv_id in publication_ids
    ]
    reference_records = [
        record
        for record in iter_matchable_reference_records_from_directory(corpus_path)
        if record.arxiv_id in publication_ids
    ]
    return bibtex_records, reference_records


def _reference_metadata(
    reference_records: Iterable[ReferenceRecord],
) -> dict[tuple[str, str], dict[str, object]]:
    """Build deterministic, label-free metadata for each citing/reference pair."""

    best: dict[tuple[str, str], ReferenceRecord] = {}
    for record in reference_records:
        key = (record.arxiv_id, record.ref_arxiv_id)
        old = best.get(key)
        if old is None or _reference_quality(record) > _reference_quality(old):
            best[key] = record
    return {
        key: {
            "doi": record.ref_doi,
            "year": record.ref_publication_year,
            "venue": record.ref_venue,
        }
        for key, record in best.items()
    }


def _reference_quality(record: ReferenceRecord) -> tuple[int, int, int, str]:
    """Prefer the most complete duplicate reference deterministically."""

    completeness = sum(
        bool(value)
        for value in (
            record.ref_title,
            record.ref_authors,
            record.ref_submission_date,
            record.ref_s2_id,
        )
    )
    return (
        completeness,
        len(record.ref_title or ""),
        len(record.ref_authors),
        repr(
            (
                record.ref_title,
                record.ref_authors,
                record.ref_submission_date,
                record.ref_s2_id,
            )
        ),
    )


def _write_feature_rows(path: Path, rows: Iterable[FeatureRow]) -> None:
    """Atomically write JSONL feature rows so interrupted runs leave no partial file."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            for row in rows:
                payload = {
                    "arxiv_id": row.arxiv_id,
                    "citation_key": row.citation_key,
                    "ref_arxiv_id": row.ref_arxiv_id,
                    "partition": row.partition.value,
                    "feature_schema_version": row.feature_schema_version,
                    "values": dict(row.values),
                }
                handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
        temporary_path.replace(path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _partition_feature_rows(
    builder: FeatureBuilder,
    bibtex_by_paper: dict[str, list[BibtexRecord]],
    references_by_paper: dict[str, list[ReferenceRecord]],
    partition_by_paper: dict[str, Partition],
    metadata: dict[tuple[str, str], dict[str, object]],
    partition: str,
    counts: Counter[str],
) -> Iterable[FeatureRow]:
    for paper in sorted(bibtex_by_paper):
        if partition_by_paper[paper].value != partition:
            continue
        bibs = bibtex_by_paper[paper]
        refs = references_by_paper[paper]
        candidates = generate_candidate_pairs(bibs, refs)
        for row in builder.build_rows(
            candidates, bibs, refs, partition_by_paper, reference_metadata=metadata
        ):
            if tuple(row.values) != FEATURE_NAMES:
                raise AssertionError("feature row names/order must match FEATURE_NAMES")
            counts[partition] += 1
            yield row


def build_features(
    data_root: str | Path,
    partition_manifest_path: str | Path,
    output_dir: str | Path,
    *,
    range_ids: Sequence[str] | None = None,
) -> FeatureBuildReport:
    """Fit train-only TF-IDF and write label-free 26-feature JSONL artifacts."""

    data_root = Path(data_root)
    output_dir = Path(output_dir)
    manifest = load_partition_manifest(partition_manifest_path)
    selected_ranges = _selected_range_ids(manifest, range_ids)

    records_by_range: dict[str, tuple[list[BibtexRecord], list[ReferenceRecord]]] = {}
    for selected_range in _selected_range_ids(manifest, None):
        publication_ids = {
            arxiv_id
            for arxiv_id, record in manifest.items()
            if record.range_id == selected_range
        }
        records_by_range[selected_range] = _range_records(
            data_root,
            selected_range,
            publication_ids,
        )

    partition_by_paper = {
        arxiv_id: record.partition for arxiv_id, record in manifest.items()
    }
    all_bibtex = [
        record
        for bibtex_records, _ in records_by_range.values()
        for record in bibtex_records
    ]
    all_references = [
        record
        for _, reference_records in records_by_range.values()
        for record in reference_records
    ]
    train_ids = {
        arxiv_id
        for arxiv_id, record in manifest.items()
        if record.partition is Partition.TRAIN
    }
    builder = FeatureBuilder().fit_on_train(
        (record for record in all_bibtex if record.arxiv_id in train_ids),
        (record for record in all_references if record.arxiv_id in train_ids),
        partition_by_paper,
    )
    metadata = _reference_metadata(all_references)

    summaries: list[RangeFeatureBuild] = []
    for selected_range in selected_ranges:
        bibtex_records, reference_records = records_by_range[selected_range]
        bibtex_by_paper: dict[str, list[BibtexRecord]] = defaultdict(list)
        references_by_paper: dict[str, list[ReferenceRecord]] = defaultdict(list)
        for record in bibtex_records:
            bibtex_by_paper[record.arxiv_id].append(record)
        for record in reference_records:
            references_by_paper[record.arxiv_id].append(record)
        range_manifest = {
            record.partition.value
            for record in manifest.values()
            if record.range_id == selected_range
        }
        counts: Counter[str] = Counter()
        output_files: list[str] = []
        for partition in (
            item.value for item in Partition if item.value in range_manifest
        ):
            path = output_dir / partition / f"{selected_range}.jsonl"

            _write_feature_rows(
                path,
                _partition_feature_rows(
                    builder,
                    bibtex_by_paper,
                    references_by_paper,
                    partition_by_paper,
                    metadata,
                    partition,
                    counts,
                ),
            )
            output_files.append(str(path))
        feature_count = counts.total()
        summaries.append(
            RangeFeatureBuild(
                range_id=selected_range,
                bibtex_records=len(bibtex_records),
                reference_records=len(reference_records),
                candidate_pairs=feature_count,
                feature_rows=feature_count,
                output_files=tuple(output_files),
            )
        )
    return FeatureBuildReport(
        cleaning_policy_version=CLEANING_POLICY_VERSION,
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        feature_names=FEATURE_NAMES,
        ranges=tuple(summaries),
    )


def dry_run(
    data_root: str | Path,
    partition_manifest_path: str | Path,
    labels_path: str | Path,
    *,
    range_ids: Sequence[str] | None = None,
) -> DryRunReport:
    """Count selected M1/M2 records and candidate pairs without writing output."""

    data_root = Path(data_root)
    manifest = load_partition_manifest(partition_manifest_path)
    labels = load_manual_labels(labels_path, manifest)
    labels_by_range: dict[str, list[LabelRecord]] = defaultdict(list)
    for label in labels:
        labels_by_range[manifest[label.arxiv_id].range_id].append(label)

    summaries: list[RangeDryRun] = []
    for selected_range in _selected_range_ids(manifest, range_ids):
        records = {
            arxiv_id: record
            for arxiv_id, record in manifest.items()
            if record.range_id == selected_range
        }
        publication_ids = set(records)
        bibtex_records, reference_records = _range_records(
            data_root,
            selected_range,
            publication_ids,
        )
        candidates = list(generate_candidate_pairs(bibtex_records, reference_records))
        counts: dict[str, Counter[str]] = defaultdict(Counter)
        for label in labels_by_range[selected_range]:
            partition = manifest[label.arxiv_id].partition.value
            counts[partition][label.status.value] += 1
        found_bibtex = {record.arxiv_id for record in bibtex_records}
        summaries.append(
            RangeDryRun(
                range_id=selected_range,
                publications=len(publication_ids),
                bibtex_records=len(bibtex_records),
                reference_records=len(reference_records),
                candidate_pairs=len(candidates),
                labels=len(labels_by_range[selected_range]),
                labels_by_partition_status={
                    partition: dict(statuses) for partition, statuses in counts.items()
                },
                missing_bibtex_publications=tuple(
                    sorted(publication_ids - found_bibtex)
                ),
            )
        )
    return DryRunReport(tuple(summaries))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    dry_parser = subparsers.add_parser(
        "dry-run",
        help="Count selected M1/M2 records and candidate pairs.",
    )
    dry_parser.add_argument("--data-root", required=True, type=Path)
    dry_parser.add_argument("--partition-manifest", required=True, type=Path)
    dry_parser.add_argument("--labels", required=True, type=Path)
    dry_parser.add_argument(
        "--range-id",
        dest="range_ids",
        action="append",
        help="Limit the report to one or more range IDs.",
    )
    dry_parser.add_argument("--json-output", type=Path)
    build_parser = subparsers.add_parser(
        "build-features",
        help="Fit train-only TF-IDF and write label-free feature rows.",
    )
    build_parser.add_argument("--data-root", required=True, type=Path)
    build_parser.add_argument("--partition-manifest", required=True, type=Path)
    build_parser.add_argument("--output-dir", required=True, type=Path)
    build_parser.add_argument(
        "--range-id",
        dest="range_ids",
        action="append",
        help="Limit output to one or more range IDs; fitting still uses all train ranges.",
    )
    build_parser.add_argument("--json-output", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "dry-run":
        report = dry_run(
            args.data_root,
            args.partition_manifest,
            args.labels,
            range_ids=args.range_ids,
        )
    elif args.command == "build-features":
        report = build_features(
            args.data_root,
            args.partition_manifest,
            args.output_dir,
            range_ids=args.range_ids,
        )
    else:
        raise AssertionError(f"unsupported command: {args.command}")
    print(report.format_text())
    if args.json_output:
        args.json_output.parent.mkdir(parents=True, exist_ok=True)
        args.json_output.write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
