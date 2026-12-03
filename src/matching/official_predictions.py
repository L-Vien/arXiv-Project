"""Export ranked top-five predictions for every official BibTeX entry."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from itertools import groupby
from pathlib import Path

import joblib
import pyarrow as pa
import pyarrow.parquet as pq

from .contracts import FeatureRow, Partition, PredictionRow
from .features import FEATURE_SCHEMA_VERSION
from .loading import iter_bibtex_records_from_file
from .member_dataset import SCHEMAS
from .pipeline import load_manual_labels, load_partition_manifest
from .ranking import rank_candidate_groups

ROOT = Path(__file__).resolve().parents[2]
FIELDS = (
    "arxiv_id",
    "partition",
    "citation_key",
    "groundtruth_arxiv_id",
    "cand_1",
    "cand_2",
    "cand_3",
    "cand_4",
    "cand_5",
)


def _feature_rows(path: Path):
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            payload = json.loads(line)
            if payload.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
                raise ValueError(
                    f"stale feature schema in {path}: expected "
                    f"{FEATURE_SCHEMA_VERSION}, got "
                    f"{payload.get('feature_schema_version')!r}"
                )
            yield FeatureRow(
                arxiv_id=payload["arxiv_id"],
                citation_key=payload["citation_key"],
                ref_arxiv_id=payload["ref_arxiv_id"],
                partition=payload["partition"],
                feature_schema_version=payload["feature_schema_version"],
                values=payload["values"],
            )


def export_predictions(
    data_root: Path,
    model_path: Path,
    output_path: Path,
    parquet_path: Path | None = None,
) -> dict[str, int]:
    official = data_root / "m3/official"
    manifest = load_partition_manifest(official / "partition_manifest.csv")
    labels = load_manual_labels(official / "labels_modeling.csv", manifest)
    expected_entries = set()
    for range_id in sorted({assignment.range_id for assignment in manifest.values()}):
        for record in iter_bibtex_records_from_file(
            data_root / "m2" / range_id / "bibtex.jsonl"
        ):
            if record.arxiv_id in manifest:
                expected_entries.add((record.arxiv_id, record.citation_key))
    label_entries = {(label.arxiv_id, label.citation_key) for label in labels}
    if label_entries != expected_entries:
        missing = sorted(expected_entries - label_entries)
        extra = sorted(label_entries - expected_entries)
        raise ValueError(
            f"official labels do not cover every BibTeX entry: "
            f"missing={missing[:3]}, extra={extra[:3]}"
        )
    by_paper = defaultdict(list)
    for label in labels:
        by_paper[label.arxiv_id].append(label)
    model = joblib.load(model_path)
    if getattr(model, "feature_schema_version", None) != FEATURE_SCHEMA_VERSION:
        raise ValueError(
            "model feature schema mismatch: expected "
            f"{FEATURE_SCHEMA_VERSION}, got "
            f"{getattr(model, 'feature_schema_version', None)!r}"
        )
    results: list[PredictionRow] = []
    seen: set[str] = set()
    for partition in Partition:
        for path in sorted(
            (official / "features" / partition.value).glob("range-*.jsonl")
        ):
            for paper, rows in groupby(
                _feature_rows(path), key=lambda row: row.arxiv_id
            ):
                if paper in seen:
                    raise ValueError(f"duplicate publication in feature files: {paper}")
                seen.add(paper)
                ranked = rank_candidate_groups(model.score(list(rows)), top_k=5)
                for label in by_paper[paper]:
                    ids = [
                        item.ref_arxiv_id
                        for item in ranked.get((paper, label.citation_key), [])
                    ]
                    ids.extend([None] * (5 - len(ids)))
                    results.append(
                        PredictionRow(
                            arxiv_id=paper,
                            partition=partition,
                            citation_key=label.citation_key,
                            groundtruth_arxiv_id=label.groundtruth_arxiv_id,
                            cand_1=ids[0],
                            cand_2=ids[1],
                            cand_3=ids[2],
                            cand_4=ids[3],
                            cand_5=ids[4],
                        )
                    )
    for paper in sorted(set(by_paper) - seen):
        partition = manifest[paper].partition
        for label in by_paper[paper]:
            results.append(
                PredictionRow(
                    paper, partition, label.citation_key, label.groundtruth_arxiv_id
                )
            )
    results.sort(key=lambda row: (row.partition.value, row.arxiv_id, row.citation_key))
    if len(results) != len(labels):
        raise ValueError("prediction count differs from label count")
    records = [
        {
            name: (
                getattr(row, name).value if name == "partition" else getattr(row, name)
            )
            for name in FIELDS
        }
        for row in results
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(records)
    parquet_path = parquet_path or output_path.with_suffix(".parquet")
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(
        pa.Table.from_pylist(records, schema=SCHEMAS["predictions"]), parquet_path
    )
    return {
        "predictions": len(results),
        "publications": len(by_paper),
        "without_candidates": len(set(by_paper) - seen),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT.parent / "data")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--parquet-output", type=Path)
    args = parser.parse_args()
    model_path = (
        args.model
        or args.data_root / "m3/official/models-v2/logistic_regression.joblib"
    )
    output_path = args.output or args.data_root / "m3/official/predictions.csv"
    parquet_path = (
        args.parquet_output
        or args.data_root / "m3/official/predictions/part-00000.parquet"
    )
    print(
        json.dumps(
            export_predictions(args.data_root, model_path, output_path, parquet_path),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
