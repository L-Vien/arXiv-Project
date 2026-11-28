import json

import pytest

from src.matching.official_split import _validate_auto_label_report


def test_official_split_rejects_unversioned_automatic_labels(tmp_path):
    report = tmp_path / "auto_label_report.json"
    report.write_text(json.dumps({"labels": 113341}), encoding="utf-8")

    with pytest.raises(ValueError, match="stale or unknown cleaning policy"):
        _validate_auto_label_report(report)


def test_official_split_accepts_current_cleaning_and_feature_versions(tmp_path):
    report = tmp_path / "auto_label_report.json"
    report.write_text(
        json.dumps(
            {"cleaning_policy_version": "2.0", "feature_schema_version": "2.0"}
        ),
        encoding="utf-8",
    )

    _validate_auto_label_report(report)
