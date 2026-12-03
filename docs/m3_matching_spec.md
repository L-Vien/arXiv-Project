# Milestone 3 matching specification

## 1. Scope and reproducibility

Milestone 3 matches each normalized BibTeX entry in a citing arXiv publication
to at most one arXiv reference from the **same** citing publication. The group
uses one frozen M1/M2 input version, one feature schema, one split policy, one
model-selection policy, and one output schema.

Generated data stays outside Git under a runtime data root. Set that root with
`M3_DATA_ROOT` or the pipeline's `--data-root` option. Local and Colab paths
therefore differ only in configuration, never in code or matching keys.

## 2. Range ownership

`input/member_ranges.csv` records the lecturer-assigned ranges. It is still
required even though the lecturer supplied the ranges: it is the machine-
readable source of truth used to validate ownership, build per-member datasets,
and make the exact assignment reproducible.

The frozen paper-ID lists in `input/member-paper-ids/`, rather than numeric
start/end comparisons, must be used when filtering a cross-month range.

## 3. Input layout

`input/input_manifest.json` describes paths relative to the runtime data root.
The M1 inputs are under `m1/range-XX/<paper-id>/`, and the M2 tables are under
`m2/range-XX/{bibtex,elements,hierarchy}.jsonl`.

## 3.1 Loader interface

The loader is deliberately streaming because the complete M2 outputs contain
millions of rows. It accepts a portable `data_root` and a `range_id`:

```python
iter_bibtex_records(data_root, range_id) -> Iterator[BibtexRecord]
iter_matchable_reference_records(data_root, range_id) -> Iterator[ReferenceRecord]
iter_reference_documents(data_root, range_id) -> Iterator[(arxiv_id, raw_references)]
iter_bibtex_records_from_file(path) -> Iterator[BibtexRecord]
iter_matchable_reference_records_from_directory(path) -> Iterator[ReferenceRecord]
```

`iter_bibtex_records` reads `m2/<range_id>/bibtex.jsonl` one row at a time.
`iter_matchable_reference_records` reads M1
`m1/<range_id>/<paper>/references.json` and yields only references with a
non-null `ref_arxiv_id`; raw references without an arXiv target remain in M1
for the final Hugging Face `references` table.

This is the handoff contract for Quốc Học and Bảo Nhi: they consume normalized
`BibtexRecord` and `ReferenceRecord`, never machine-specific paths or raw JSON.
The explicit-path variants support member-specific storage layouts and are the
preferred interface for CLI validation.

### 3.2 Metadata semantics used by M3

The public `references` Parquet table keeps the required course schema only.
M3 reads the M1 schema-v2 working records, whose additional fields are retained
in the M1 output and loader contract:

| Field | Meaning | Use in matching |
| --- | --- | --- |
| `bibtex.year` | Year declared by the citation itself | Compare to candidate publication year; retain null when absent. |
| `ref_publication_year` / `ref_publication_date` | Bibliographic publication metadata from Semantic Scholar | Weak compatibility feature; may differ from preprint timing. |
| `ref_submission_date` | First submission of the candidate's arXiv record | Separate temporal feature; never substituted for publication year. |
| `doi` / `ref_doi` | Canonical bare DOI, if present | Exact equality is a strong positive; missing DOI is not a negative. |
| `journal` / `ref_venue` | Citation container and candidate venue | Weak normalized similarity feature; a mismatch is not a rejection. |

Feature engineering must use explicit missingness flags (for example
`both_doi_present`, `publication_year_available`) rather than coercing unknown
values to empty strings or zero. DOI equality may be used as a high-confidence
rule or feature; title and author evidence remain necessary when DOI is absent.

## 4. Canonical values and missing-value policy

All `arxiv_id` and `ref_arxiv_id` values are strings in canonical base-ID form:

```text
arXiv:2609.7834v2 -> 2609.07834
1706.03762v7      -> 1706.03762
hep-th/9901001v2  -> hep-th/9901001
```

Version suffixes, `arXiv:` prefixes, URL prefixes, whitespace, filesystem slugs
such as `2609-07834`, and numeric casts are forbidden in table keys. Filesystem
slugs are only an M1 storage detail; `metadata.json.arxiv_id` is authoritative.

Missing values are represented as follows:

| Field type | Representation |
| --- | --- |
| Missing scalar metadata | Parquet null / Python `None` |
| Missing authors | Empty list |
| Missing prediction candidate | Null |
| Missing ground truth for `no_match` | Null |
| Missing IDs | Null; never `"None"`, `"null"`, or `""` |

Similarity features involving a missing source field are `0`, with a separate
missing indicator. `year_abs_diff` is `0` when either year is missing and must
be paired with `year_missing = 1`.

## 5. Shared records

The definitions in `src/matching/contracts.py` are the code source of truth.

| Record | Key | Required fields |
| --- | --- | --- |
| `BibtexRecord` | `(arxiv_id, citation_key)` | `entry_type`, title/authors/year/DOI metadata |
| `ReferenceRecord` | `(arxiv_id, ref_arxiv_id)` | cited-paper metadata |
| `LabelRecord` | `(arxiv_id, citation_key)` | ground truth, source, status, audit fields |
| `CandidatePair` | `(arxiv_id, citation_key, ref_arxiv_id)` | candidate reference ID |
| `PartitionRecord` | `arxiv_id` | member, range, partition, label source |
| `PredictionRow` | `(arxiv_id, citation_key)` | partition, nullable ground truth, `cand_1` … `cand_5` |

### Labels

`label_source` is `manual` or `automatic`.

```text
status = match    -> groundtruth_arxiv_id is non-null
status = no_match -> groundtruth_arxiv_id is null
status = uncertain -> temporary manual-review state; never train/evaluate on it
```

One BibTeX entry has at most one ground-truth reference. No-match must not be
represented as a fake candidate ID.

## 6. Candidate, split, and feature rules

- Candidates are generated only within a single citing publication.
- Only references with a non-null `ref_arxiv_id` produce candidates.
- Duplicate reference IDs are deduplicated before ranking.
- A publication with zero candidates retains its BibTeX entries and yields null
  prediction candidate columns.
- Ties break by score descending, title similarity descending, then
  `ref_arxiv_id` ascending.
- Split by publication, never by candidate pair or BibTeX row.
- Partition names are exactly `train`, `valid`, and `test`.
- Fit TF-IDF/vectorizers on training publications only; transform valid/test.
- Do not use ground truth, partition, label source, annotator, reviewer, or
  test-derived statistics as model features.

## 6.1 Input validation and manual-selection inventory

Before labeling, validate M3 input records per range:

- duplicate BibTeX key: `(arxiv_id, citation_key)`;
- duplicate matchable reference key: `(arxiv_id, ref_arxiv_id)`;
- citing publication outside its frozen ID list;
- candidate pair whose BibTeX/reference does not belong to the same citing
  publication;
- publication assigned to more than one split.

The publication inventory contains `bibtex_count`, `reference_count`,
`arxiv_reference_count`, `estimated_matchable_entries`, title/author/year
missing rates, and duplicate reference count. The selection script screens for
at least 30 plausible matches in its preferred tier, using same-paper arXiv ID,
DOI, and title signals; it relaxes this threshold if the range has too few
candidates. The estimate is a review aid, not a substitute for the 20
human-confirmed matches required in each official manual publication.

## 7. Manual and automatic labels

Each member labels five assigned publications (3 train, 1 valid, 1 test) and
one backup publication. The labeling tool receives BibTeX records, references,
candidate pairs, and the assignment manifest; it emits one `LabelRecord` per
BibTeX entry.

The lecturer's Q&A clarifies that the manual-label requirement counts confirmed
BibTeX–reference matches. Each of a member's five official manual publications
needs at least 20 matching pairs, giving at least 100 per member. A reviewed
`no_match` entry remains in the internal entry table as an all-negative row but
does not count toward this quota or the MRR query set. Selection uses a
reproducible *estimate* of matchable entries; only human-confirmed matches
satisfy the quota. Final-label validation and official-split validation both
enforce these counts.

Manual labels are reviewed before use. A fixed-weight rule uses manual
validation labels to choose one threshold before automatic labeling; no
trained matching model generates automatic labels. Supervised rankers are
trained only after the manual and automatic pools are assembled. Manual test
labels are held out from threshold and model selection.
Automatic labeling runs only on non-manual publications after a single shared
threshold is frozen. Automatic labels and manual labels are stored separately.
The automatic pool is a reproducible random sample of at least 10% of eligible
non-manual publications per member. A sampled publication remains in that
10% even if the heuristic matches zero BibTeX entries; there is no minimum
automatic-match count per publication. The auto-label report records how many
sampled publications have zero matches.

For `predictions`, the project chooses the lecturer-accepted full-entry option:
one row per BibTeX entry in each selected manual or automatic publication.
Reviewed `no_match` entries have null ground truth and remain outside MRR@5's
query set. The lecturer also accepts a match-only prediction table, but the
full-entry output preserves coverage and supports separate no-match analysis.

## 8. Outputs and ownership

```text
<data-root>/m3/
├── frozen-inputs/
├── manifests/
├── labels/manual/ and labels/automatic/
├── features/train/, features/valid/, features/test/
├── models/
├── predictions/raw/ and predictions/postprocessed/
├── member-datasets/<member_id>/
└── validation-reports/
```

Per-member Hugging Face datasets contain six configs: `papers`, `references`,
`elements`, `hierarchy`, `bibtex`, and `predictions`. Filter each config by the
citing `arxiv_id`; do **not** filter `references` by `ref_arxiv_id`.

### Official MRR@5 rule

Let Q contain only labeled BibTeX entries whose ground-truth reference exists.
Average reciprocal rank over Q. An entry scores zero if its correct reference
is outside the top five. Entries with no matching reference are excluded from
Q; when Q is empty, MRR@5 is undefined (`null` in reports). Reports include
`mrr_queries = |Q|` and `queries` for all labeled entries. No-match precision,
recall, and F1 are separate diagnostics over the labeled entries.

## 9. Dataset and evaluation results

The final dataset uses 25 reviewed manual publications with 765 confirmed
matching pairs, meeting at least 20 pairs per paper and 100 per member. It
uses 2,495 different automatic publications labeled by the predetermined rule
with threshold 0.43, selected on manual validation before any learned-model
training. The official publication split is 2,500 train / 10 valid / 10 test;
the 26-feature matrix has 2,731,544 same-paper candidate pairs. The internal
entry table has 115,223 rows, including no-match rows; 42,707 rows are
match pairs. Predictions and all six Parquet tables were exported;
all five range-scoped member packages passed validation. Exact commands are in `src/matching/README.md`, and metrics,
selection logic and limitations are in `docs/m3_model_selection.md` and
`docs/m3_evaluation_analysis.md`.
