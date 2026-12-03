"""Refresh M1 candidate data in an existing manual review without losing labels."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .cleaning import find_arxiv_id
from .contracts import normalize_arxiv_id

REVIEW_FIELDS = ("groundtruth_arxiv_id", "status", "annotator", "reviewer", "confidence", "notes")


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _candidate_ids(row: dict[str, str]) -> set[str]:
    return {
        normalize_arxiv_id(candidate["ref_arxiv_id"])
        for candidate in json.loads(row["candidates_json"])
    }


def refresh_review(
    existing_path: Path, template_path: Path, output_path: Path, report_path: Path
) -> dict[str, object]:
    old_rows = _read(existing_path)
    new_rows = _read(template_path)
    old = {(row["arxiv_id"], row["citation_key"]): row for row in old_rows}
    new = {(row["arxiv_id"], row["citation_key"]): row for row in new_rows}
    if len(old) != len(old_rows) or len(new) != len(new_rows) or old.keys() != new.keys():
        raise ValueError("review and new M1 template must have identical BibTeX entry keys")
    refreshed = []
    recheck = []
    for key, template in new.items():
        previous = old[key]
        row = {**template, **{field: previous[field] for field in REVIEW_FIELDS}}
        reasons = []
        old_ids = _candidate_ids(previous)
        new_ids = _candidate_ids(template)
        if old_ids != new_ids:
            reasons.append("candidate_ids_changed")
        elif previous["candidates_json"] != template["candidates_json"] and row["status"] == "no_match":
            reasons.append("candidate_metadata_changed_for_no_match")
        hint = find_arxiv_id(template.get("bibtex_url"), template.get("bibtex_journal"))
        if row["status"] == "no_match" and hint in new_ids:
            reasons.append("no_match_has_explicit_arxiv_candidate")
        groundtruth = normalize_arxiv_id(row["groundtruth_arxiv_id"])
        if groundtruth and groundtruth not in new_ids:
            reasons.append("groundtruth_missing_from_new_candidates")
        if reasons:
            row["reviewer"] = ""
            recheck.append({"arxiv_id": key[0], "citation_key": key[1], "reasons": reasons})
        refreshed.append(row)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=new_rows[0])
        writer.writeheader()
        writer.writerows(refreshed)
    report = {"entries": len(refreshed), "recheck_entries": len(recheck), "recheck": recheck}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--existing", type=Path, required=True)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(
        refresh_review(args.existing, args.template, args.output, args.report),
        indent=2,
    ))


if __name__ == "__main__":
    main()
