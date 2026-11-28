"""Convert the official M1/M2 sources and M3 predictions to six Parquet tables."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .contracts import normalize_arxiv_id
from .dataset_validation import LOCAL_PATH_PATTERN, SENSITIVE_PATTERNS, URL_PATTERN
from .member_dataset import SCHEMAS, TABLES
from .pipeline import load_partition_manifest

ROOT = Path(__file__).resolve().parents[2]
M2_TABLES = ("elements", "hierarchy", "bibtex")


class TableWriter:
    def __init__(self, path: Path, table: str, batch_size: int = 50_000) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.schema = SCHEMAS[table]
        self.writer = pq.ParquetWriter(path, self.schema, compression="snappy")
        self.rows: list[dict[str, object]] = []
        self.count = 0
        self.batch_size = batch_size

    def append(self, row: dict[str, object]) -> None:
        self.rows.append(row)
        if len(self.rows) >= self.batch_size:
            self.flush()

    def flush(self) -> None:
        if self.rows:
            self.writer.write_table(pa.Table.from_pylist(self.rows, schema=self.schema))
            self.count += len(self.rows)
            self.rows.clear()

    def close(self) -> int:
        self.flush()
        self.writer.close()
        return self.count


def _canonical(table: str, row: dict[str, object]) -> dict[str, object]:
    result = {}
    for field in SCHEMAS[table]:
        value = row.get(field.name)
        if field.name in {"arxiv_id", "ref_arxiv_id"}:
            value = normalize_arxiv_id(value)
        elif value == "" and field.nullable:
            value = None
        result[field.name] = value
    return result


def export_source_tables(
    data_root: Path,
    output_root: Path,
    range_manifest: Path = ROOT / "input/member_ranges.csv",
    paper_id_root: Path = ROOT / "input/member-paper-ids",
) -> dict[str, int]:
    official = data_root / "m3/official"
    matching_manifest = load_partition_manifest(official / "partition_manifest.csv")
    by_range: dict[str, set[str]] = {}
    with range_manifest.open(newline="", encoding="utf-8") as handle:
        for member in csv.DictReader(handle):
            ids = {
                normalize_arxiv_id(value)
                for value in (paper_id_root / f"{member['member_id']}.txt")
                .read_text(encoding="utf-8")
                .splitlines()
                if value.strip()
            }
            if None in ids or member["range_id"] in by_range:
                raise ValueError(f"invalid assigned IDs for {member['range_id']}")
            by_range[member["range_id"]] = ids
    assigned = set().union(*by_range.values())
    if sum(map(len, by_range.values())) != len(assigned):
        raise ValueError("assigned publication ranges overlap")
    if set(matching_manifest) - assigned:
        raise ValueError("matching publications fall outside assigned ranges")
    writers = {
        table: TableWriter(output_root / table / "part-00000.parquet", table)
        for table in TABLES
        if table != "predictions"
    }
    redacted_elements = 0
    deduplicated_references = 0
    try:
        for range_id, ids in sorted(by_range.items()):
            for paper in sorted(ids):
                directory = data_root / "corpus" / range_id / paper.replace(".", "-", 1)
                metadata = json.loads(
                    (directory / "metadata.json").read_text(encoding="utf-8")
                )
                writers["papers"].append(_canonical("papers", metadata))
                references = json.loads(
                    (directory / "references.json").read_text(encoding="utf-8")
                )
                seen_references: dict[str, dict[str, object]] = {}
                for reference in references["references"]:
                    ref_id = normalize_arxiv_id(reference.get("ref_arxiv_id"))
                    if ref_id is None:
                        continue
                    canonical = _canonical("references", reference)
                    previous = seen_references.get(ref_id)
                    if previous is not None:
                        if previous != canonical:
                            raise ValueError(
                                f"conflicting duplicate reference: {paper}/{ref_id}"
                            )
                        deduplicated_references += 1
                        continue
                    seen_references[ref_id] = canonical
                    writers["references"].append(canonical)
        for range_id, ids in sorted(by_range.items()):
            for table in M2_TABLES:
                path = data_root / "m2" / range_id / f"{table}.jsonl"
                with path.open(encoding="utf-8") as handle:
                    for line in handle:
                        row = json.loads(line)
                        if normalize_arxiv_id(row.get("arxiv_id")) in ids:
                            if (
                                table == "elements"
                                and isinstance(row.get("content"), str)
                                and (
                                    LOCAL_PATH_PATTERN.search(
                                        URL_PATTERN.sub("", row["content"])
                                    )
                                    or any(
                                        pattern.search(row["content"])
                                        for pattern in SENSITIVE_PATTERNS
                                    )
                                )
                            ):
                                row["content"] = "[redacted sensitive content]"
                                redacted_elements += 1
                            writers[table].append(_canonical(table, row))
    finally:
        counts = {table: writer.close() for table, writer in writers.items()}
    prediction_path = official / "predictions/part-00000.parquet"
    predictions = pq.read_table(prediction_path)
    if predictions.schema != SCHEMAS["predictions"]:
        raise ValueError(
            "official predictions schema differs from the six-table contract"
        )
    target = output_root / "predictions/part-00000.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(predictions, target, compression="snappy")
    counts["predictions"] = predictions.num_rows
    if counts["papers"] != len(assigned):
        raise ValueError("papers table does not cover all assigned publications")
    (output_root / "source_report.json").write_text(
        json.dumps(
            {
                "tables": counts,
                "publications": len(assigned),
                "matching_publications": len(matching_manifest),
                "redacted_elements": redacted_elements,
                "deduplicated_references": deduplicated_references,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT.parent / "data")
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument(
        "--range-manifest", type=Path, default=ROOT / "input/member_ranges.csv"
    )
    parser.add_argument(
        "--paper-id-root", type=Path, default=ROOT / "input/member-paper-ids"
    )
    args = parser.parse_args()
    print(
        json.dumps(
            export_source_tables(
                args.data_root,
                args.output_root,
                args.range_manifest,
                args.paper_id_root,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
