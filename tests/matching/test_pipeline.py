from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.matching.pipeline import (
    build_features,
    dry_run,
    load_manual_labels,
    load_partition_manifest,
    main,
)


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )


def _fixture_data_root(tmp_path: Path) -> tuple[Path, Path, Path]:
    data_root = tmp_path / "data"
    manifest_path = tmp_path / "partition_manifest.csv"
    labels_path = tmp_path / "labels.csv"

    manifest = pd.DataFrame(
        [
            {
                "arxiv_id": "2601.00001",
                "member_id": "member-a",
                "range_id": "range-01",
                "partition": "train",
                "label_source": "manual",
            },
            {
                "arxiv_id": "2601.00002",
                "member_id": "member-a",
                "range_id": "range-01",
                "partition": "valid",
                "label_source": "manual",
            },
        ]
    )
    manifest.to_csv(manifest_path, index=False)

    labels = pd.DataFrame(
        [
            {
                "arxiv_id": "2601.00001",
                "citation_key": "paper-a",
                "groundtruth_arxiv_id": "1706.03762",
                "label_source": "manual",
                "status": "match",
                "annotator": "member-a",
                "reviewer": "member-b",
            },
            {
                "arxiv_id": "2601.00002",
                "citation_key": "paper-b",
                "groundtruth_arxiv_id": "",
                "label_source": "manual",
                "status": "no_match",
                "annotator": "member-a",
                "reviewer": "member-b",
            },
        ]
    )
    labels.to_csv(labels_path, index=False)

    _write_jsonl(
        data_root / "m2/range-01/bibtex.jsonl",
        [
            {
                "arxiv_id": "2601.00001",
                "citation_key": "paper-a",
                "entry_type": "article",
                "title": "Paper A",
            },
            {
                "arxiv_id": "2601.00001",
                "citation_key": "paper-a2",
                "entry_type": "article",
                "title": "Paper A second citation",
            },
            {
                "arxiv_id": "2601.00002",
                "citation_key": "paper-b",
                "entry_type": "article",
                "title": "Paper B",
            },
        ],
    )
    _write_jsonl(
        data_root / "corpus/range-01/2601-00001/references.json",
        [
            {
                "arxiv_id": "2601.00001",
                "references": [
                    {
                        "ref_arxiv_id": "1706.03762",
                        "ref_title": "Attention Is All You Need",
                    },
                    {"ref_title": "No arXiv ID"},
                ],
            }
        ],
    )
    _write_jsonl(
        data_root / "corpus/range-01/2601-00002/references.json",
        [{"arxiv_id": "2601.00002", "references": []}],
    )
    return data_root, manifest_path, labels_path


def test_dry_run_reports_selected_records_and_candidates(tmp_path: Path) -> None:
    data_root, manifest_path, labels_path = _fixture_data_root(tmp_path)

    report = dry_run(data_root, manifest_path, labels_path)

    assert report.total_publications == 2
    assert report.total_bibtex_records == 3
    assert report.total_reference_records == 1
    assert report.total_candidate_pairs == 2
    assert report.labels_by_partition_status == {
        "train": {"match": 1},
        "valid": {"no_match": 1},
    }
    assert report.ranges[0].range_id == "range-01"
    assert report.ranges[0].candidate_pairs == 2


def test_dry_run_cli_can_write_json_report(tmp_path: Path, capsys) -> None:
    data_root, manifest_path, labels_path = _fixture_data_root(tmp_path)
    json_path = tmp_path / "report.json"

    assert (
        main(
            [
                "dry-run",
                "--data-root",
                str(data_root),
                "--partition-manifest",
                str(manifest_path),
                "--labels",
                str(labels_path),
                "--json-output",
                str(json_path),
            ]
        )
        == 0
    )

    assert "M3 dry-run" in capsys.readouterr().out
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["totals"]["candidate_pairs"] == 2


def test_build_features_writes_versioned_label_free_rows(tmp_path: Path) -> None:
    data_root, manifest_path, _ = _fixture_data_root(tmp_path)
    output_dir = tmp_path / "features"

    report = build_features(data_root, manifest_path, output_dir)

    assert report.cleaning_policy_version == "2.0"
    assert report.feature_schema_version == "2.0"
    assert len(report.feature_names) == 26
    assert report.total_feature_rows == 2

    train_path = output_dir / "train" / "range-01.jsonl"
    valid_path = output_dir / "valid" / "range-01.jsonl"
    assert train_path.is_file()
    assert valid_path.is_file()
    train_rows = [
        json.loads(line) for line in train_path.read_text(encoding="utf-8").splitlines()
    ]
    assert len(train_rows) == 2
    assert train_rows[0]["feature_schema_version"] == "2.0"
    assert tuple(train_rows[0]["values"]) == report.feature_names
    assert "status" not in train_rows[0]
    assert "groundtruth_arxiv_id" not in train_rows[0]
    assert valid_path.read_text(encoding="utf-8") == ""


def test_build_features_cli_can_write_json_report(tmp_path: Path, capsys) -> None:
    data_root, manifest_path, _ = _fixture_data_root(tmp_path)
    output_dir = tmp_path / "features"
    json_path = tmp_path / "feature-report.json"

    assert (
        main(
            [
                "build-features",
                "--data-root",
                str(data_root),
                "--partition-manifest",
                str(manifest_path),
                "--output-dir",
                str(output_dir),
                "--json-output",
                str(json_path),
            ]
        )
        == 0
    )

    assert "M3 feature build" in capsys.readouterr().out
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["cleaning_policy_version"] == "2.0"
    assert payload["feature_schema_version"] == "2.0"
    assert payload["totals"]["feature_rows"] == 2


def test_label_loader_preserves_na_citation_key(tmp_path: Path) -> None:
    _, manifest_path, labels_path = _fixture_data_root(tmp_path)
    labels = pd.read_csv(labels_path, dtype=str, keep_default_na=False)
    labels.loc[0, "citation_key"] = "NA"
    labels.to_csv(labels_path, index=False)

    loaded = load_manual_labels(labels_path, load_partition_manifest(manifest_path))

    assert loaded[0].citation_key == "NA"
