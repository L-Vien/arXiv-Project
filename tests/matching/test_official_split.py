import json

import pytest

from src.matching.official_split import _validate_auto_label_report, _validate_manual_quota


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


def test_manual_quota_counts_only_confirmed_matches():
    manifest = [
        {"arxiv_id": f"2601.{i:05d}", "member_id": "member", "partition": partition}
        for i, partition in enumerate(("train", "train", "train", "valid", "test"), 1)
    ]
    labels = [
        {"arxiv_id": row["arxiv_id"], "status": "match", "groundtruth_arxiv_id": "1706.03762"}
        for row in manifest for _ in range(20)
    ]
    labels.append({"arxiv_id": manifest[0]["arxiv_id"], "status": "no_match", "groundtruth_arxiv_id": ""})

    assert _validate_manual_quota(manifest, labels)["member"] == {
        "publications": 5, "reviewed_entries": 101, "confirmed_matches": 100,
    }

    labels[0]["status"] = "no_match"
    labels[0]["groundtruth_arxiv_id"] = ""
    with pytest.raises(ValueError, match="19 confirmed matches"):
        _validate_manual_quota(manifest, labels)
