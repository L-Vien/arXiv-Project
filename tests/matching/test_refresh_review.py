import csv
import json

import pytest

from src.matching.refresh_review import refresh_review


def _write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def _row(key, *, status, candidates, reviewer="reviewer", journal=""):
    return {
        "arxiv_id": "2609.00001",
        "citation_key": key,
        "bibtex_url": "",
        "bibtex_journal": journal,
        "candidates_json": json.dumps(candidates),
        "groundtruth_arxiv_id": "1706.03762" if status == "match" else "",
        "status": status,
        "annotator": "annotator",
        "reviewer": reviewer,
        "confidence": "high",
        "notes": "kept",
    }


def test_refresh_review_keeps_matches_and_flags_new_candidate(tmp_path):
    old = tmp_path / "old.csv"
    new = tmp_path / "new.csv"
    output = tmp_path / "refreshed.csv"
    report_path = tmp_path / "report.json"
    original = [{"ref_arxiv_id": "1706.03762", "ref_title": "First"}]
    enriched = [{"ref_arxiv_id": "1706.03762", "ref_title": "First", "ref_doi": "10.1234/example"}]
    added = enriched + [{"ref_arxiv_id": "2605.27028", "ref_title": "New"}]
    _write(old, [
        _row("a", status="match", candidates=original),
        _row("b", status="no_match", candidates=original, journal="arXiv:2605.27028"),
    ])
    _write(new, [
        _row("a", status="", candidates=enriched),
        _row("b", status="", candidates=added, journal="arXiv:2605.27028"),
    ])

    report = refresh_review(old, new, output, report_path)
    with output.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))

    assert rows[0]["status"] == "match"
    assert rows[0]["reviewer"] == "reviewer"
    assert rows[0]["notes"] == "kept"
    assert json.loads(rows[0]["candidates_json"]) == enriched
    assert rows[1]["status"] == "no_match"
    assert rows[1]["reviewer"] == ""
    assert {"candidate_ids_changed", "no_match_has_explicit_arxiv_candidate"} == set(report["recheck"][0]["reasons"])
    assert report["recheck_entries"] == 1


def test_refresh_review_rejects_different_bibtex_keys(tmp_path):
    old = tmp_path / "old.csv"
    new = tmp_path / "new.csv"
    _write(old, [_row("a", status="match", candidates=[])])
    _write(new, [_row("b", status="", candidates=[])])

    with pytest.raises(ValueError, match="identical BibTeX entry keys"):
        refresh_review(old, new, tmp_path / "out.csv", tmp_path / "report.json")
