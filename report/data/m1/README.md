# M1 report inputs

`runs.csv.gz`, `papers.csv.gz`, and `versions.csv.gz` are compact extracts from the five official M1 run directories in `data/outputs-m1` and the corresponding final working corpus in `data/m1`. The Jupyter Book reads these files to generate its tables and figures at build time. They contain IDs, statuses, counts, timing, and sizes, but no paper source text.

Regenerate from the project parent directory with:

```bash
python arXiv-Project-Report/scripts/build_m1_report_data.py \
  --outputs-root data/outputs-m1 \
  --corpus-root data/m1 \
  --output-root arXiv-Project-Report/book/data/m1
```

`provenance.json` records the run IDs, input fingerprints, and SHA-256 hashes of each run's `input.json`, `summary.json`, `run_state.json`, `discovery.jsonl`, and `manifest.jsonl`. The exporter checks publication and version counts, corpus IDs, reference counts and statuses, and version statuses. It records retained-file size discrepancies for analysis rather than silently correcting them.

The `runs.csv.gz` time fields come from `run_state.json` (`created_at_utc`, `updated_at_utc`) and the earliest/latest `references.json` `timestamp` values. They identify the observation window for each range; later reference-date enrichment is counted separately because its execution time was not recorded in the five run summaries.
