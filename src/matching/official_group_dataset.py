"""Prepare the six-table group dataset in the course submission layout."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .member_dataset import SCHEMAS, TABLES

ROOT = Path(__file__).resolve().parents[2]


def _card(publications: int, redacted_elements: int) -> str:
    configs = "\n".join(
        f"  - config_name: {table}\n"
        "    data_files:\n"
        "      - split: train\n"
        f"        path: data/{table}/*.parquet"
        for table in TABLES
    )
    return (
        f"---\nconfigs:\n{configs}\n---\n\n"
        "# arXiv reference matching dataset\n\n"
        f"This group dataset contains {publications:,} citing publications and six "
        "Parquet tables from Milestones 1–3. Each table is a separate "
        "configuration.\n\n"
        "The `predictions` table has one row per BibTeX entry in the selected "
        "M3 manual and automatic publications. `partition` is "
        "`train`, `valid`, or `test`; `cand_1` through `cand_5` are ranked "
        "arXiv-keyed references from the same publication. Null candidates "
        "mean fewer than five candidates. A null `groundtruth_arxiv_id` "
        "does not enter the MRR@5 query set.\n\n"
        "Automatic labels are heuristic pseudo-labels and "
        "their evaluation is not independent evidence of model accuracy. "
        f"{redacted_elements} parsed text elements were redacted because they "
        "contained a local path or token-like content.\n"
    )


def prepare_group_dataset(source_root: Path, output_root: Path) -> dict[str, int]:
    if output_root.exists():
        raise FileExistsError(f"group dataset already exists: {output_root}")
    counts = {}
    for table in TABLES:
        source = source_root / table / "part-00000.parquet"
        parquet = pq.ParquetFile(source)
        if parquet.schema_arrow != SCHEMAS[table]:
            raise ValueError(f"schema mismatch: {table}")
        counts[table] = parquet.metadata.num_rows
    if counts["bibtex"] < counts["predictions"]:
        raise ValueError("predictions exceed the full BibTeX corpus")
    source_report = json.loads((source_root / "source_report.json").read_text())
    redacted_elements = source_report["redacted_elements"]
    for table in TABLES:
        destination = output_root / "data" / table
        destination.mkdir(parents=True, exist_ok=True)
        source = source_root / table / "part-00000.parquet"
        shards = 0
        for batch in pq.ParquetFile(source).iter_batches(batch_size=100_000):
            path = destination / f"part-{shards:05d}.parquet"
            pq.write_table(
                pa.Table.from_batches([batch], schema=SCHEMAS[table]),
                path,
                compression="snappy",
            )
            shards += 1
        if shards == 0:
            pq.write_table(
                pa.Table.from_pylist([], schema=SCHEMAS[table]),
                destination / "part-00000.parquet",
                compression="snappy",
            )
    (output_root / "README.md").write_text(
        _card(counts["papers"], redacted_elements), encoding="utf-8"
    )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT.parent / "data")
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--output-root", type=Path)
    args = parser.parse_args()
    official = args.data_root / "m3/official"
    print(
        json.dumps(
            prepare_group_dataset(
                args.source_root or official / "source_tables",
                args.output_root or official / "group_dataset",
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
