from __future__ import annotations

import csv
import json
from pathlib import Path

import pandas as pd

from src.matching import auto_label as module
from src.matching.cleaning import CLEANING_POLICY_VERSION
from src.matching.contracts import BibtexRecord, ReferenceRecord
from src.matching.features import FEATURE_SCHEMA_VERSION


def test_auto_label_scoring_uses_shared_unicode_and_author_cleaning() -> None:
    bib = BibtexRecord(
        arxiv_id="2601.00001",
        citation_key="key",
        entry_type="article",
        title=r"Sch{\"o}dinger: A+B",
        authors=("Ashish Vaswani", "Päprer, P."),
    )
    ref = ReferenceRecord(
        arxiv_id="2601.00001",
        ref_arxiv_id="1706.03762",
        ref_title="Schödinger A + B",
        ref_authors=("Vaswani, A.", "Päprer, Paul"),
        ref_publication_year=2017,
    )

    assert module._score(bib, ref) == 0.65


def test_auto_label_covers_every_entry_and_excludes_manual_pool(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(module, "ROOT", tmp_path)
    input_root = tmp_path / "input/member-paper-ids"
    input_root.mkdir(parents=True)
    (tmp_path / "input/member_ranges.csv").write_text(
        "member_id,range_id\nmember-a,range-01\n", encoding="utf-8"
    )
    (input_root / "member-a.txt").write_text(
        "2601.00001\n2601.00002\n2601.00003\n2601.00004\n",
        encoding="utf-8",
    )
    data_root = tmp_path / "data"
    m3 = data_root / "m3"
    (m3 / "manifests").mkdir(parents=True)
    pd.DataFrame(
        [
            {
                "arxiv_id": "2601.00001",
                "member_id": "member-a",
                "range_id": "range-01",
                "partition": "train",
                "label_source": "manual",
            }
        ]
    ).to_csv(m3 / "manifests/partition_manifest.csv", index=False)
    bibtex = data_root / "m2/range-01/bibtex.jsonl"
    bibtex.parent.mkdir(parents=True)
    rows = [
        {
            "arxiv_id": paper,
            "citation_key": key,
            "entry_type": "article",
            "title": title,
        }
        for paper, key, title in (
            ("2601.00001", "manual", "Manual"),
            ("2601.00002", "one", "Matching title"),
            ("2601.00002", "two", "Unrelated"),
            ("2601.00003", "three", "Something"),
            ("2601.00004", "four", "Other"),
        )
    ]
    bibtex.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    for paper in ("2601.00002", "2601.00003", "2601.00004"):
        path = (
            data_root / "corpus/range-01" / paper.replace(".", "-") / "references.json"
        )
        path.parent.mkdir(parents=True)
        path.write_text(
            json.dumps(
                {
                    "arxiv_id": paper,
                    "references": [
                        {"ref_arxiv_id": "1706.03762", "ref_title": "Matching title"}
                    ]
                    if paper == "2601.00002"
                    else [],
                }
            ),
            encoding="utf-8",
        )

    output = tmp_path / "output"
    report = module.auto_label(data_root, output, fraction=1, threshold=0.39)
    with (output / "labels_automatic.csv").open(newline="", encoding="utf-8") as handle:
        labels = list(csv.DictReader(handle))

    assert report["publications"] == 3
    assert report["cleaning_policy_version"] == CLEANING_POLICY_VERSION
    assert report["feature_schema_version"] == FEATURE_SCHEMA_VERSION
    assert report["coverage_met"] is True
    assert len(labels) == 4
    assert all(row["arxiv_id"] != "2601.00001" for row in labels)
    assert (
        next(row for row in labels if row["citation_key"] == "one")[
            "groundtruth_arxiv_id"
        ]
        == "1706.03762"
    )
    assert (
        next(row for row in labels if row["citation_key"] == "three")["status"]
        == "no_match"
    )
