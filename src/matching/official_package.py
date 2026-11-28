"""Build and validate all five member datasets from official Parquet tables."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .dataset_validation import validate_dataset
from .member_dataset import build_member_dataset
from .publishing import generate_card

ROOT = Path(__file__).resolve().parents[2]


def package_members(
    input_root: Path,
    output_root: Path,
    range_manifest: Path,
    paper_id_root: Path,
    overwrite: bool = False,
) -> dict[str, dict[str, object]]:
    with range_manifest.open(newline="", encoding="utf-8") as handle:
        members = list(csv.DictReader(handle))
    results = {}
    for member in members:
        member_id = member["member_id"]
        summary = build_member_dataset(
            member_id,
            range_manifest,
            input_root,
            output_root,
            overwrite=overwrite,
            paper_id_list=paper_id_root / f"{member_id}.txt",
        )
        directory = output_root / member_id
        range_summary = (
            f"{member['range_id']} "
            f"({member['start_arxiv_id']}–{member['end_arxiv_id']})"
        )
        generate_card(directory, member_id, range_summary)
        report = validate_dataset(
            directory,
            member_id,
            range_manifest,
            directory / "member_dataset_validation.json",
        )
        results[member_id] = {
            "row_counts": summary["row_counts"],
            "passed": report["passed"],
            "errors": len(report["errors"]),
            "warnings": len(report["warnings"]),
        }
        if not report["passed"]:
            raise ValueError(
                f"validation failed for member {member_id}: {report['errors'][:3]}"
            )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT.parent / "data")
    parser.add_argument("--input-root", type=Path)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument(
        "--range-manifest", type=Path, default=ROOT / "input/member_ranges.csv"
    )
    parser.add_argument(
        "--paper-id-root", type=Path, default=ROOT / "input/member-paper-ids"
    )
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    official = args.data_root / "m3/official"
    print(
        json.dumps(
            package_members(
                args.input_root or official / "source_tables",
                args.output_root or official / "member_datasets",
                args.range_manifest,
                args.paper_id_root,
                args.overwrite,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
