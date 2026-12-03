"""Combine reviewed manual and automatic M3 pools into the official split."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from .cleaning import CLEANING_POLICY_VERSION
from .contracts import LabelSource, Partition, normalize_arxiv_id
from .features import FEATURE_SCHEMA_VERSION
from .pipeline import load_manual_labels, load_partition_manifest

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_FIELDS = ("arxiv_id", "member_id", "range_id", "partition", "label_source")
LABEL_FIELDS = (
    "arxiv_id",
    "citation_key",
    "groundtruth_arxiv_id",
    "label_source",
    "status",
    "annotator",
    "reviewer",
    "confidence",
    "notes",
    "member_id",
    "range_id",
    "partition",
)


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _write(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _validate_auto_label_report(path: Path) -> None:
    report = json.loads(path.read_text(encoding="utf-8"))
    if (
        report.get("cleaning_policy_version") != CLEANING_POLICY_VERSION
        or report.get("feature_schema_version") != FEATURE_SCHEMA_VERSION
    ):
        raise ValueError(
            "automatic labels were generated with a stale or unknown cleaning "
            "policy; rerun `python -m src.matching.auto_label` before building "
            "the official split"
        )


def _validate_manual_quota(
    manifest_rows: list[dict[str, str]], labels: list[dict[str, str]]
) -> dict[str, dict[str, int]]:
    assignments = {row["arxiv_id"]: row for row in manifest_rows}
    if len(assignments) != len(manifest_rows):
        raise ValueError("duplicate manual publication in manifest")
    matches = Counter(
        row["arxiv_id"] for row in labels
        if row["status"] == "match" and row["groundtruth_arxiv_id"]
    )
    reviewed = Counter(row["arxiv_id"] for row in labels)
    results: dict[str, dict[str, int]] = {}
    for member in sorted({row["member_id"] for row in manifest_rows}):
        papers = [row for row in manifest_rows if row["member_id"] == member]
        partitions = Counter(row["partition"] for row in papers)
        if len(papers) != 5 or partitions != {"train": 3, "valid": 1, "test": 1}:
            raise ValueError(f"manual split must be 3 train, 1 valid, 1 test for {member}")
        for row in papers:
            paper = row["arxiv_id"]
            if matches[paper] < 20:
                raise ValueError(
                    f"manual publication {paper} has {matches[paper]} confirmed matches; need at least 20"
                )
        total = sum(matches[row["arxiv_id"]] for row in papers)
        if total < 100:
            raise ValueError(f"member {member} has {total} confirmed matches; need at least 100")
        results[member] = {
            "publications": len(papers),
            "reviewed_entries": sum(reviewed[row["arxiv_id"]] for row in papers),
            "confirmed_matches": total,
        }
    return results


def build_official_split(data_root: Path, output_dir: Path) -> dict[str, object]:
    m3 = data_root / "m3"
    manual_manifest_path = m3 / "manifests/partition_manifest.csv"
    auto_manifest_path = m3 / "labels/automatic/partition_manifest_automatic.csv"
    auto_report_path = m3 / "labels/automatic/auto_label_report.json"
    manual_labels_path = m3 / "labels/manual/labels_manual_modeling.csv"
    auto_labels_path = m3 / "labels/automatic/labels_automatic.csv"
    _validate_auto_label_report(auto_report_path)
    manual_manifest = load_partition_manifest(manual_manifest_path)
    manual_labels = load_manual_labels(manual_labels_path, manual_manifest)
    manual_rows = _rows(manual_manifest_path)
    manual_quota = _validate_manual_quota(manual_rows, _rows(manual_labels_path))
    auto_rows = _rows(auto_manifest_path)
    combined = manual_rows + auto_rows
    ids = [row["arxiv_id"] for row in combined]
    if len(ids) != len(set(ids)):
        raise ValueError("manual and automatic publication pools overlap")
    for row in auto_rows:
        if row["label_source"] != LabelSource.AUTOMATIC.value:
            raise ValueError("automatic manifest contains non-automatic publication")
        Partition(row["partition"])

    auto_labels = _rows(auto_labels_path)
    labels = _rows(manual_labels_path) + auto_labels
    for row in labels:
        row["groundtruth_arxiv_id"] = (
            normalize_arxiv_id(row["groundtruth_arxiv_id"]) or ""
        )
    label_keys = [(row["arxiv_id"], row["citation_key"]) for row in labels]
    if len(label_keys) != len(set(label_keys)):
        raise ValueError("duplicate citation labels in combined pool")
    if {row["arxiv_id"] for row in labels} != set(ids):
        raise ValueError("manifest and labels cover different publications")
    assignments = {row["arxiv_id"]: row for row in combined}
    for row in labels:
        assignment = assignments[row["arxiv_id"]]
        if row["label_source"] != assignment["label_source"]:
            raise ValueError("label source differs from manifest")
        if row["partition"] != assignment["partition"]:
            raise ValueError("label partition differs from manifest")
    members = {row["member_id"] for row in combined}
    for member in members:
        for source in (LabelSource.MANUAL.value, LabelSource.AUTOMATIC.value):
            relevant = [
                row
                for row in combined
                if row["member_id"] == member and row["label_source"] == source
            ]
            counts = Counter(row["partition"] for row in relevant)
            if counts["valid"] != 1 or counts["test"] != 1 or counts["train"] < 1:
                raise ValueError(f"invalid split for {member}/{source}: {counts}")
    # Parse the combined labels using the same contract as model training.
    _write(output_dir / "partition_manifest.csv", MANIFEST_FIELDS, combined)
    parsed_manifest = load_partition_manifest(output_dir / "partition_manifest.csv")
    _write(output_dir / "labels_modeling.csv", LABEL_FIELDS, labels)
    parsed_labels = load_manual_labels(
        output_dir / "labels_modeling.csv", parsed_manifest
    )
    if len(parsed_labels) != len(manual_labels) + len(auto_labels):
        raise AssertionError("combined label count changed")
    report = {
        "publications": len(combined),
        "labels": len(labels),
        "manual_publications": len(manual_rows),
        "automatic_publications": len(auto_rows),
        "partitions": dict(Counter(row["partition"] for row in combined)),
        "label_sources": dict(Counter(row["label_source"] for row in labels)),
        "manual_quota": manual_quota,
    }
    (output_dir / "split_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT.parent / "data")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    output = args.output_dir or args.data_root / "m3/official"
    print(json.dumps(build_official_split(args.data_root, output), indent=2))


if __name__ == "__main__":
    main()
