import csv
import json

import pytest

from src.matching.assemble_manual import assemble_manual


def _write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _bundle(tmp_path, *, short_paper=False):
    data_root = tmp_path / "data"
    selection_root = tmp_path / "selection"
    labeling_root = tmp_path / "labeling"
    members = tmp_path / "member_ranges.csv"
    _write_csv(members, ["member_id", "range_id"], [{"member_id": "m", "range_id": "range-01"}])
    papers = [f"2601.{number:05d}" for number in range(1, 7)]
    partitions = ("train", "train", "train", "valid", "test", "spare")
    assignment = [
        {
            "arxiv_id": paper,
            "member_id": "m",
            "range_id": "range-01",
            "partition": partition,
            "label_source": "manual",
        }
        for paper, partition in zip(papers, partitions)
    ]
    _write_csv(
        selection_root / "range-01/manual_publication_assignment_m.csv",
        list(assignment[0]),
        assignment,
    )
    bibtex = data_root / "m2/range-01/bibtex.jsonl"
    bibtex.parent.mkdir(parents=True)
    labels = []
    with bibtex.open("w", encoding="utf-8") as handle:
        for paper, partition in zip(papers, partitions):
            count = 1 if partition == "spare" else 20
            for number in range(count):
                key = f"key-{number}"
                handle.write(json.dumps({
                    "arxiv_id": paper,
                    "citation_key": key,
                    "entry_type": "article",
                }) + "\n")
                matched = partition != "spare" and not (short_paper and paper == papers[0] and number == 0)
                labels.append({
                    "arxiv_id": paper,
                    "citation_key": key,
                    "groundtruth_arxiv_id": "1706.03762" if matched else "",
                    "label_source": "manual",
                    "status": "match" if matched else "no_match",
                    "annotator": "a",
                    "reviewer": "b" if partition in {"valid", "test"} else "",
                    "confidence": "",
                    "notes": "",
                })
    _write_csv(labeling_root / "range-01/labels_final.csv", list(labels[0]), labels)
    return data_root, selection_root, labeling_root, members


def test_assemble_manual_writes_official_rows_and_spare_separately(tmp_path):
    data_root, selection_root, labeling_root, members = _bundle(tmp_path)
    report = assemble_manual(data_root, selection_root, labeling_root, data_root / "m3", members)

    assert report["manual_publications"] == 5
    assert report["spare_publications"] == 1
    assert report["manual_entries"] == 100
    assert report["manual_quota"]["m"]["confirmed_matches"] == 100
    with (data_root / "m3/labels/manual/labels_manual_modeling.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 100
    assert {row["partition"] for row in rows} == {"train", "valid", "test"}


def test_assemble_manual_rejects_paper_with_fewer_than_twenty_matches(tmp_path):
    data_root, selection_root, labeling_root, members = _bundle(tmp_path, short_paper=True)

    with pytest.raises(ValueError, match="19 confirmed matches"):
        assemble_manual(data_root, selection_root, labeling_root, data_root / "m3", members)
    assert not (data_root / "m3/manifests/partition_manifest.csv").exists()
