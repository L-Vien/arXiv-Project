from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.matching.baseline import load_feature_rows, main, run_baseline
from src.matching.features import FEATURE_SCHEMA_VERSION


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )


def _fixture_data_root(tmp_path: Path) -> Path:
    data_root = tmp_path / "data"
    m3_root = data_root / "m3"
    (m3_root / "manifests").mkdir(parents=True)
    (m3_root / "labels/manual").mkdir(parents=True)

    pd.DataFrame(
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
            {
                "arxiv_id": "2601.00003",
                "member_id": "member-a",
                "range_id": "range-01",
                "partition": "test",
                "label_source": "manual",
            },
        ]
    ).to_csv(m3_root / "manifests/partition_manifest.csv", index=False)

    pd.DataFrame(
        [
            {
                "arxiv_id": "2601.00001",
                "citation_key": "paper-a",
                "groundtruth_arxiv_id": "1706.03762",
                "label_source": "manual",
                "status": "match",
            },
            {
                "arxiv_id": "2601.00002",
                "citation_key": "paper-b",
                "groundtruth_arxiv_id": "",
                "label_source": "manual",
                "status": "no_match",
            },
            {
                "arxiv_id": "2601.00003",
                "citation_key": "paper-c",
                "groundtruth_arxiv_id": "1706.03763",
                "label_source": "manual",
                "status": "match",
            },
        ]
    ).to_csv(
        m3_root / "labels/manual/labels_manual_modeling.csv",
        index=False,
    )

    feature_template = {
        "title_jaccard": 1.0,
        "doi_exact": 1,
    }
    _write_jsonl(
        m3_root / "features/train/range-01.jsonl",
        [
            {
                "arxiv_id": "2601.00001",
                "citation_key": "paper-a",
                "ref_arxiv_id": "1706.03762",
                "partition": "train",
                "feature_schema_version": FEATURE_SCHEMA_VERSION,
                "values": feature_template,
            },
            {
                "arxiv_id": "2601.00001",
                "citation_key": "paper-a",
                "ref_arxiv_id": "1706.03763",
                "partition": "train",
                "feature_schema_version": FEATURE_SCHEMA_VERSION,
                "values": {"title_jaccard": 0.0, "doi_exact": 0},
            },
        ],
    )
    _write_jsonl(
        m3_root / "features/valid/range-01.jsonl",
        [
            {
                "arxiv_id": "2601.00002",
                "citation_key": "paper-b",
                "ref_arxiv_id": "1706.03764",
                "partition": "valid",
                "feature_schema_version": FEATURE_SCHEMA_VERSION,
                "values": feature_template,
            }
        ],
    )
    _write_jsonl(
        m3_root / "features/test/range-01.jsonl",
        [
            {
                "arxiv_id": "2601.00003",
                "citation_key": "paper-c",
                "ref_arxiv_id": "1706.03763",
                "partition": "test",
                "feature_schema_version": FEATURE_SCHEMA_VERSION,
                "values": feature_template,
            }
        ],
    )
    return data_root


def test_baseline_loader_rejects_features_from_old_schema(tmp_path: Path) -> None:
    path = tmp_path / "features/train/range-01.jsonl"
    _write_jsonl(
        path,
        [
            {
                "arxiv_id": "2601.00001",
                "citation_key": "paper-a",
                "ref_arxiv_id": "1706.03762",
                "partition": "train",
                "feature_schema_version": "1.0",
                "values": {},
            }
        ],
    )

    with pytest.raises(ValueError, match="invalid feature row") as error:
        load_feature_rows(tmp_path / "features", "train")
    assert "feature schema mismatch: expected 2.0, got '1.0'" in str(
        error.value.__cause__
    )


def test_baseline_cli_writes_reusable_model_and_report(tmp_path: Path, capsys) -> None:
    data_root = _fixture_data_root(tmp_path)
    model_path = tmp_path / "model.joblib"
    report_path = tmp_path / "report.json"

    assert (
        main(
            [
                "--data-root",
                str(data_root),
                "--model-output",
                str(model_path),
                "--report-output",
                str(report_path),
            ]
        )
        == 0
    )

    assert model_path.is_file()
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["model_type"] == "logistic_regression"
    assert payload["feature_schema_version"] == FEATURE_SCHEMA_VERSION
    assert payload["cleaning_policy_version"] == "2.0"
    assert payload["threshold_selected_on"] == "valid"
    assert payload["feature_counts"] == {"train": 2, "valid": 1, "test": 1}
    assert payload["valid"]["queries"] == 1
    assert payload["valid"]["mrr_queries"] == 0
    assert payload["valid"]["mrr_at_5"] is None
    assert payload["test"]["mrr_queries"] == 1
    assert payload["test"]["mrr_at_5"] == 1.0
    assert "baseline" in capsys.readouterr().out


def test_rule_based_baseline_cli_does_not_require_model_training(
    tmp_path: Path,
) -> None:
    data_root = _fixture_data_root(tmp_path)
    model_path = tmp_path / "rule-model.joblib"
    report_path = tmp_path / "rule-report.json"

    assert (
        main(
            [
                "--data-root",
                str(data_root),
                "--model-type",
                "rule_based",
                "--model-output",
                str(model_path),
                "--report-output",
                str(report_path),
            ]
        )
        == 0
    )

    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["model_type"] == "rule_based"
    assert payload["training"] is False
    assert model_path.is_file()


def test_baseline_refuses_to_evaluate_uncertain_labels(tmp_path: Path) -> None:
    data_root = _fixture_data_root(tmp_path)
    labels_path = data_root / "m3/labels/manual/labels_manual_modeling.csv"
    labels = pd.read_csv(labels_path, dtype=str, keep_default_na=False)
    labels.loc[labels["arxiv_id"] == "2601.00002", "status"] = "uncertain"
    labels.to_csv(labels_path, index=False)

    with pytest.raises(ValueError, match="uncertain labels cannot be evaluated"):
        run_baseline(data_root, model_type="rule_based")
