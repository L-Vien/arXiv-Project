"""The final corpus contains every assigned paper, including unlabeled papers."""

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from src.matching.member_dataset import SCHEMAS
from src.matching.official_dataset import export_source_tables


def test_export_covers_assigned_corpus_but_limits_predictions(tmp_path: Path) -> None:
    data = tmp_path / "data"
    official = data / "m3/official"
    official.mkdir(parents=True)
    (official / "partition_manifest.csv").write_text(
        "arxiv_id,member_id,range_id,partition,label_source\n"
        "2609.00001,m,range-01,train,manual\n",
        encoding="utf-8",
    )
    predictions = official / "predictions/part-00000.parquet"
    predictions.parent.mkdir()
    pq.write_table(
        pa.Table.from_pylist(
            [{"arxiv_id": "2609.00001", "partition": "train", "citation_key": "a"}],
            schema=SCHEMAS["predictions"],
        ),
        predictions,
    )
    ranges = tmp_path / "ranges.csv"
    ranges.write_text("member_id,range_id\nm,range-01\n", encoding="utf-8")
    ids = tmp_path / "ids"
    ids.mkdir()
    (ids / "m.txt").write_text("2609.00001\n2609.00002\n", encoding="utf-8")

    for paper in ("2609.00001", "2609.00002"):
        directory = data / "corpus/range-01" / paper.replace(".", "-", 1)
        directory.mkdir(parents=True)
        (directory / "metadata.json").write_text(
            json.dumps({"arxiv_id": paper, "title": "Paper"}), encoding="utf-8"
        )
        reference = {"arxiv_id": paper, "ref_arxiv_id": "1706.03762"}
        (directory / "references.json").write_text(
            json.dumps({"references": [reference, reference]}), encoding="utf-8"
        )

    m2 = data / "m2/range-01"
    m2.mkdir(parents=True)
    for table, make_row in (
        (
            "elements",
            lambda p: {
                "arxiv_id": p,
                "element_id": p,
                "kind": "sentence",
                "content": "text",
            },
        ),
        (
            "hierarchy",
            lambda p: {
                "arxiv_id": p,
                "version": 1,
                "element_id": p,
                "parent_id": "root",
            },
        ),
        (
            "bibtex",
            lambda p: {"arxiv_id": p, "citation_key": "a", "entry_type": "article"},
        ),
    ):
        (m2 / f"{table}.jsonl").write_text(
            "".join(
                json.dumps(make_row(p)) + "\n" for p in ("2609.00001", "2609.00002")
            ),
            encoding="utf-8",
        )

    output = tmp_path / "output"
    counts = export_source_tables(data, output, ranges, ids)
    assert counts == {
        "papers": 2,
        "references": 2,
        "elements": 2,
        "hierarchy": 2,
        "bibtex": 2,
        "predictions": 1,
    }
    assert (
        json.loads((output / "source_report.json").read_text())[
            "deduplicated_references"
        ]
        == 2
    )
