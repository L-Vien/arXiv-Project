from __future__ import annotations

import csv
import json
from pathlib import Path

import joblib
import pyarrow.parquet as pq
import pytest

from src.matching.baseline import RuleBasedRanker
from src.matching.features import FEATURE_SCHEMA_VERSION
from src.matching.member_dataset import SCHEMAS
from src.matching.official_predictions import export_predictions


def test_predictions_include_bibtex_entries_with_no_candidates(tmp_path: Path) -> None:
    official = tmp_path / "m3/official"
    official.mkdir(parents=True)
    (official / "partition_manifest.csv").write_text(
        "arxiv_id,member_id,range_id,partition,label_source\n2601.00001,a,range-01,test,manual\n2601.00002,a,range-01,test,manual\n",
        encoding="utf-8",
    )
    (official / "labels_modeling.csv").write_text(
        "arxiv_id,citation_key,groundtruth_arxiv_id,label_source,status\n2601.00001,a,1706.03762,manual,match\n2601.00002,b,,manual,no_match\n",
        encoding="utf-8",
    )
    bibtex = tmp_path / "m2/range-01/bibtex.jsonl"
    bibtex.parent.mkdir(parents=True)
    bibtex.write_text(
        "".join(
            json.dumps({"arxiv_id": paper, "citation_key": key, "entry_type": "article"}) + "\n"
            for paper, key in (("2601.00001", "a"), ("2601.00002", "b"))
        ),
        encoding="utf-8",
    )
    path = official / "features/test/range-01.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "arxiv_id": "2601.00001",
                "citation_key": "a",
                "ref_arxiv_id": "1706.03762",
                "partition": "test",
                "feature_schema_version": FEATURE_SCHEMA_VERSION,
                "values": {"title_jaccard": 1.0},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    model_path = tmp_path / "rule.joblib"
    joblib.dump(RuleBasedRanker(), model_path)

    report = export_predictions(tmp_path, model_path, tmp_path / "predictions.csv")
    with (tmp_path / "predictions.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    assert report == {"predictions": 2, "publications": 2, "without_candidates": 1}
    assert rows[0]["cand_1"] == "1706.03762"
    assert rows[1]["cand_1"] == ""
    table = pq.read_table(tmp_path / "predictions.parquet")
    assert table.schema == SCHEMAS["predictions"]
    assert table.num_rows == 2
    assert table.column("cand_1").to_pylist() == ["1706.03762", None]


def test_predictions_reject_missing_bibtex_entry_in_labels(tmp_path: Path) -> None:
    official = tmp_path / "m3/official"
    official.mkdir(parents=True)
    (official / "partition_manifest.csv").write_text(
        "arxiv_id,member_id,range_id,partition,label_source\n2601.00001,a,range-01,test,manual\n",
        encoding="utf-8",
    )
    (official / "labels_modeling.csv").write_text(
        "arxiv_id,citation_key,groundtruth_arxiv_id,label_source,status\n2601.00001,a,1706.03762,manual,match\n",
        encoding="utf-8",
    )
    bibtex = tmp_path / "m2/range-01/bibtex.jsonl"
    bibtex.parent.mkdir(parents=True)
    bibtex.write_text(
        "".join(
            json.dumps({"arxiv_id": "2601.00001", "citation_key": key, "entry_type": "article"}) + "\n"
            for key in ("a", "b")
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="do not cover every BibTeX entry"):
        export_predictions(tmp_path, tmp_path / "unused.joblib", tmp_path / "predictions.csv")
