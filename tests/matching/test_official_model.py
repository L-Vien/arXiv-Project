from __future__ import annotations

import json
from pathlib import Path

from src.matching.contracts import LabelRecord, PartitionRecord
from src.matching.official_model import sample_training_rows


def test_training_sample_keeps_truth_and_hardest_negative(tmp_path: Path) -> None:
    root = tmp_path / "features/train"
    root.mkdir(parents=True)
    rows = [
        {
            "arxiv_id": "2601.00001",
            "citation_key": "a",
            "ref_arxiv_id": ref,
            "partition": "train",
            "feature_schema_version": "1.0",
            "values": {"title_jaccard": score},
        }
        for ref, score in (
            ("1706.03762", 0.8),
            ("1706.03763", 0.7),
            ("1706.03764", 0.1),
        )
    ]
    (root / "range-01.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    labels = [LabelRecord("2601.00001", "a", "1706.03762", "manual", "match")]
    manifest = {
        "2601.00001": PartitionRecord(
            "2601.00001", "member-a", "range-01", "train", "manual"
        )
    }

    sampled, counts = sample_training_rows(tmp_path / "features", labels, manifest)

    assert {row.ref_arxiv_id for row in sampled} == {"1706.03762", "1706.03763"}
    assert counts == {
        "candidate_rows": 3,
        "sampled_rows": 2,
        "positives": 1,
        "hard_negatives": 1,
    }
