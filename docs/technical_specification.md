# Technical specification — arXiv corpus and citation matching

## 1. System overview

The project turns assigned arXiv IDs into a versioned paper corpus, extracts structured content and BibTeX citations, then ranks arXiv references for each citation. The three milestones form one data flow:

```text
Assigned arXiv IDs
  → M1: papers, versions, sources, reference metadata
  → M2: elements, hierarchy, BibTeX entries
  → M3: labeled citation–reference pairs, features, ranked predictions
  → six Parquet tables for group and member datasets
```

M1 and M2 process the assigned corpus. M3 trains and evaluates on selected publications, while its dataset export includes the full M1/M2 corpus. Generated corpus files, labels, models and Parquet outputs live outside the source repository; code, tests, input lists and documentation remain in it.

## 2. Shared identifiers and data boundaries

The stable paper key is the base arXiv ID without a version suffix, URL or `arXiv:` prefix. A version number belongs in a separate field. Filesystem directory slugs are storage details and never table keys. `arxiv_id` identifies the citing paper; `ref_arxiv_id` identifies a cited paper. Every candidate pair must belong to one citing paper.

`input/member_ranges.csv` records member ownership; frozen ID lists in `input/member-paper-ids/` define the exact assigned papers, including cross-month ranges. M1's working corpus uses `corpus/<paper-key>/`; the M3 input snapshot uses `m1/range-XX/<paper-key>/` and M2 tables use `m2/range-XX/*.jsonl`. `input/input_manifest.json` describes these paths relative to the runtime data root. M3 uses `M3_DATA_ROOT` or `--data-root` so local and Colab runs share the same identifiers and logic.

Missing scalar metadata is null, not a string sentinel. An empty author list represents no known authors. Publication year and first arXiv submission date are distinct: a missing publication year is never filled from `ref_submission_date`.

## 3. M1 — crawling and reference collection

`src/crawling/pipeline.py` discovers assigned papers and all available versions through arXiv, downloads each source (or a PDF fallback where applicable), verifies file integrity, and extracts usable `.tex`, `.bib` and `.bbl` files. `metadata.json` stores paper metadata. `references.json` stores Semantic Scholar reference metadata and the arXiv identifiers needed by M3.

Discovery is persisted before downstream processing. Each requested ID or discovered version receives an explicit outcome, so a failed download does not silently disappear. JSON/JSONL journals and atomic checkpoints support resuming an interrupted run. Request pacing, bounded retries, `Retry-After` handling and error logs limit the impact of remote-service failures. Before parsing, reconciliation checks that every discovered version has a source-status record.

The working corpus is organized by paper and version:

```text
corpus/<paper-key>/
  metadata.json
  references.json
  v1/source_status.json
  v1/*.tex, *.bib, *.bbl
  ...
```

M1 keeps raw references without an arXiv ID in the working corpus. Only references with a non-null `ref_arxiv_id` can become M3 matching candidates. Semantic Scholar publication metadata and the cited paper's first arXiv submission date remain separate fields.

## 4. M2 — parsing and structural extraction

`src/parsing/cli.py` selects papers from the local M1 corpus. `src/parsing/pipeline.py` gathers each version's files, parses the LaTeX structure, extracts BibTeX entries and citation mappings, normalizes text and hierarchy nodes, deduplicates content across versions, then validates the result. Source-less and partially parsed versions retain explicit status and diagnostics.

M2 exports range-level `elements.jsonl`, `hierarchy.jsonl` and `bibtex.jsonl`. `elements` contains unique content nodes such as headings, sentences, formulas and figures. `hierarchy` records parent links and the version in which each node appears. `bibtex` contains normalized citation metadata keyed by `(arxiv_id, citation_key)`. Provenance, version manifests, validation reports, statistics and benchmarks accompany the main tables. Publication batches are merged into deterministic outputs to keep memory bounded.

## 5. M3 — labeling, ranking and evaluation

`src/matching/` loads normalized M2 BibTeX entries and M1 references. Candidate generation pairs an entry only with arXiv-keyed references from the same citing paper; duplicate reference IDs are removed. A paper with no candidates still yields prediction rows with null candidate columns.

Five manually reviewed publications per member form the manual pool: three train, one valid and one test. The pool contains 25 papers, 765 confirmed matches and 50 reviewed `no_match` entries. Each official manual paper has at least 20 confirmed matches and each member at least 100. A fixed rule, calibrated on manual validation at threshold `0.43`, labels 2,495 different papers. These automatic labels are pseudo-labels and are stored separately from manual labels. The official split is by publication: 2,500 train, 10 valid and 10 test, with no paper crossing partitions.

Each candidate receives 26 numeric features: eight title, six author, nine bibliographic or missingness, and three interaction features. Titles and names are normalized consistently; DOI equality is used only when both DOI values exist. Missing similarity values become zero alongside explicit missingness flags. Word and character TF-IDF vocabularies are fit on training publications only. The three evaluated rankers are a fixed rule baseline, Logistic Regression and Random Forest. Model and threshold selection use validation data; test data is reported afterward. The [model selection report](m3_model_selection.md) records the decision; the [evaluation report](m3_evaluation_analysis.md) defines and justifies all 26 features and analyzes the results.

`predictions` has one row per BibTeX entry in every selected M3 publication. `groundtruth_arxiv_id` is null for `no_match`, and `cand_1` through `cand_5` hold ranked reference IDs or null when fewer candidates exist. MRR@5 averages reciprocal rank only over entries with a confirmed matching reference. No-match precision, recall and F1 evaluate a separate thresholded rejection decision.

## 6. Published data contract

The group and each member package expose six Parquet configurations. Member packages filter all tables by the citing `arxiv_id`; the `references` table is never filtered by `ref_arxiv_id`.

| Table | Key | Contents |
|---|---|---|
| `papers` | `arxiv_id` | Paper title, authors, submission and revision dates, venue |
| `references` | `(arxiv_id, ref_arxiv_id)` | Cited-paper title, authors, first arXiv submission date, Semantic Scholar ID |
| `elements` | `(arxiv_id, element_id)` | Parsed content kind and text |
| `hierarchy` | `(arxiv_id, version, element_id, parent_id)` | Parent–child relationship per version |
| `bibtex` | `(arxiv_id, citation_key)` | Entry type, title, authors, year, DOI, journal and URL |
| `predictions` | `(arxiv_id, citation_key)` | Partition, nullable ground truth and five ranked candidates |

The public `references` table has the required six fields. M1 working records can additionally carry `ref_doi`, `ref_publication_year` and `ref_venue` for M3 feature generation. Keeping these fields in the working corpus avoids conflating publication metadata with arXiv submission metadata.

## 7. Reproducibility and validation

Run M1 before M2, reconcile version statuses, then complete manual M3 review before automatic labeling and model fitting. The pipeline validates input keys, same-paper candidates, publication-level splits, manual quotas, schema versions and Parquet packages. M1 records discovery and source outcomes; M2 records structural validation, statistics and benchmarks; M3 records split, feature, model and package-validation reports.

The main entry points are `python -m src.crawling.pipeline`, `python -m src.parsing.cli` and the commands in [the M3 workflow](../src/matching/README.md). Reproducing the results requires the frozen ID lists, the same M1/M2 input snapshot, code and schema versions, configuration, random seeds and external API assumptions. Secrets and generated data remain outside version control.
