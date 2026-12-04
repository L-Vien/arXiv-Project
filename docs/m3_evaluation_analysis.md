# M3 evaluation and analysis

M3 ranks arXiv references for BibTeX citations extracted from the same citing paper. Its reported results cover selected publications with reviewed manual labels and rule-generated automatic labels. This distinction matters: manual results test the matcher against human review, while automatic results also measure agreement with the rule that produced those labels.

## 1. Prediction and experimental design

Each candidate pairs one BibTeX entry from M2 with one arXiv-keyed M1 reference in the same publication. After cleaning the metadata, the system computes 26 features and ranks up to five references. The `predictions` table contains one row per selected BibTeX entry, its partition, nullable `groundtruth_arxiv_id` and nullable `cand_1`–`cand_5`.

The manual pool contains 25 papers and 815 reviewed entries: 765 confirmed matches and 50 `no_match` entries. A fixed rule with threshold 0.43, chosen on manual validation, labeled 2,495 separate papers. The official publication-level split contains 2,500 train, 10 valid and 10 test papers. Word and character TF-IDF fit on training publications only. Logistic Regression and Random Forest train on positive and hardest-negative pairs; the fixed rule remains the baseline. Each model's rejection threshold is calibrated on manual validation, and model selection uses overall validation before test results are reported.

## 2. Metrics and evaluation sets

For entries with a confirmed match, `MRR@5 = (1/|Q|) Σ_q RR@5(q)`, where `RR@5(q) = 1/r` when the correct reference is at rank `r ≤ 5` and zero otherwise. `Q` excludes `no_match` entries; MRR is undefined when `Q` is empty. No-match F1 separately evaluates whether the best candidate score falls below a calibrated rejection threshold. The ranked `cand_1`–`cand_5` columns are not thresholded decisions.

| Partition/source | Evaluated entries | MRR queries | `no_match` entries |
|---|---:|---:|---:|
| Valid/manual | 163 | 150 | 13 |
| Valid/automatic | 194 | 114 | 80 |
| Valid/overall | 357 | 264 | 93 |
| Test/manual | 166 | 152 | 14 |
| Test/automatic | 167 | 77 | 90 |
| Test/overall | 333 | 229 | 104 |

All three rankers achieved MRR@5 = **1.0000** on the valid and test query sets. On manual test, all 152 confirmed matches ranked first, and all three models achieved no-match F1 = **1.0000** over 166 reviewed entries at their selected thresholds. These are measured results for the selected papers and candidate lists.

## 3. Feature evidence

The 26 features cover title similarity (8), author similarity (6), bibliographic information and missingness (9), and interactions (3). Title measures handle spelling, order and LaTeX variation; author signals help distinguish similar titles; DOI is a strong but sparse exact identifier; year and venue add context. Missingness flags separate absent metadata from a real conflict. TF-IDF uses no external corpus or pretrained model.

### Definitions and rationale for all 26 features

The input is a candidate `(BibTeX entry, reference)` pair from one citing paper. Titles and venues are converted from LaTeX to normalized Unicode tokens; author names become normalized `family|initials` strings. All 26 values are numeric. A missing comparison returns zero, with separate indicators where defined. The feature schema is version 2.0 in `src/matching/features.py`.

**Title (8).** Exact agreement is useful when metadata is clean; several softer measures address shortened, reordered, misspelled or noisy titles.

| Feature | Definition | Reason for inclusion |
|---|---|---|
| `title_exact` | 1 when both nonempty cleaned titles are identical. | Direct identity evidence with low ambiguity. |
| `title_jaccard` | Shared unique title tokens / tokens in either title. | Retains word overlap when order changes. |
| `title_edit_similarity` | 1 − Levenshtein distance / longer cleaned-title length. | Captures small character-level errors. |
| `title_token_set_ratio` | RapidFuzz token-set score divided by 100. | Tolerates reordered or extra title words. |
| `title_word_tfidf_cosine` | Cosine of word unigram/bigram TF-IDF vectors. | Gives informative words and short phrases more weight. |
| `title_char_tfidf_cosine` | Cosine of character `char_wb` 3–5-gram TF-IDF vectors. | Retains partial similarity across misspellings or malformed words. |
| `title_length_ratio` | Shorter / longer cleaned-title character length. | Signals truncation or extra text; cannot establish identity alone. |
| `title_token_containment` | Shared unique tokens / size of the smaller title-token set. | Recognizes a short title contained in a longer noisy string. |

**Authors (6).** Names provide identity evidence when titles are generic; coverage and sequence measures account for incomplete lists.

| Feature | Definition | Reason for inclusion |
|---|---|---|
| `first_author_match` | 1 when both first normalized authors match. | Captures the most commonly cited author position. |
| `last_author_match` | 1 when both last normalized authors match. | Adds evidence when the first author alone is shared by multiple works. |
| `author_overlap_count` | Number of distinct normalized authors shared. | Separates one shared name from several shared names. |
| `author_jaccard` | Shared authors / authors in either list. | Adjusts overlap for list length. |
| `author_bib_coverage` | Shared authors / distinct BibTeX authors. | Allows a shortened reference list to match a fuller citation. |
| `author_sequence_similarity` | Normalized Levenshtein similarity of ordered author strings. | Uses author order, which set measures discard. |

**Bibliographic context and missingness (9).** DOI can identify a work directly; year and venue add weaker context. Missingness flags prevent an absent value from appearing to contradict a present one.

| Feature | Definition | Reason for inclusion |
|---|---|---|
| `doi_exact` | 1 when both normalized DOI values exist and match. | Strong exact identifier when available. |
| `year_exact` | 1 when both publication years exist and match. | Adds temporal support, but is weak alone. |
| `year_abs_diff` | Absolute publication-year difference; 0 if either year is missing. | Distinguishes near from distant years when both are known. |
| `venue_similarity` | RapidFuzz token-set score for cleaned journal and venue, divided by 100. | Adds publication-context evidence despite naming variation. |
| `bib_title_missing` | 1 when the cleaned BibTeX title is absent. | Separates missing citation text from disagreement. |
| `ref_title_missing` | 1 when the cleaned reference title is absent. | Separates missing candidate text from disagreement. |
| `bib_authors_missing` | 1 when the BibTeX author list is empty. | Identifies unavailable citation-side author evidence. |
| `ref_authors_missing` | 1 when the reference author list is empty. | Identifies unavailable reference-side author evidence. |
| `year_missing` | 1 when either publication year is absent. | Disambiguates `year_abs_diff = 0` caused by missing data from an exact year match. |

**Interactions (3).** These encode specific combinations that a single score does not express directly.

| Feature | Definition | Reason for inclusion |
|---|---|---|
| `high_title_author` | 1 if title edit similarity ≥ 0.90 and author Jaccard ≥ 0.50. | Marks agreement of two complementary identity signals. |
| `exact_title_year_conflict` | 1 if titles match exactly but known publication years differ. | Highlights a possible metadata conflict despite title agreement. |
| `doi_match_title_missing` | 1 if DOI matches while either title is absent. | Keeps strong identifier evidence visible when title similarity is unavailable. |

Word and character TF-IDF are fitted only on training publications. `year_exact` and `year_abs_diff` use publication year, never arXiv submission date. These rationales state the intended role of each feature; individual gains have not been measured.

The following descriptive comparison uses 765 confirmed manual pairs and, for each matching query, one negative candidate with the highest rule score:

| Measure | True pairs | Selected hard negatives | Reading |
|---|---:|---:|---|
| Median title Jaccard | 1.000 | 0.167 | Titles separate these pairs strongly. |
| Median word TF-IDF title cosine | 1.000 | 0.169 | The train-fitted representation shows the same pattern. |
| Median author Jaccard | 0.500 | 0.000 | Authors add a second identity signal. |
| Median BibTeX-author coverage | 0.700 | 0.000 | Shortened author lists can still match. |
| Exact DOI matches | 98/765 | 0/765 | Strong when present, but sparse. |
| Exact year matches | 546/765 | 587/765 | Year alone does not distinguish hard candidates. |

In this sample, title and author measures separate confirmed pairs from the selected negatives, DOI gives exact evidence for relatively few pairs, and year also matches many hard negatives. This supports using title and author signals together while treating year as context rather than a deciding signal. Missingness and interaction features address edge cases by design; their incremental value would require an ablation study. The negatives were deliberately difficult and the manual papers were chosen for enough matches, so these comparisons do not estimate full-corpus performance or each feature's effect on MRR.

## 4. Model result and error analysis

All models tied at validation MRR@5 = 1.0000 over 264 matches. Logistic Regression was selected because its overall validation no-match F1, **0.994652**, narrowly exceeded the rule baseline's **0.994595** and Random Forest's **0.989247**. The difference from the rule is about 0.000058. The [model selection report](m3_model_selection.md) gives the decision rule and test results.

One automatic-validation label illustrates a candidate-list limitation. For paper `2605.00476`, citation `Launay:2025lnc` was matched to `2502.06783` although its BibTeX title corresponds to `2512.14649`, which is absent from that paper's candidates. The resulting score measures agreement with a questionable pseudo-label, not independently verified correctness. In manual validation, `2608.02508 / wu2020rag` is a reviewed `no_match` with a title and year similar to reference `2005.11401` but a different author. The rule and forest accepted that reference at their chosen thresholds; Logistic Regression rejected it.

The manual test comprises five papers selected under a high-match quota, not a random sample of the corpus. Its perfect MRR does not establish full-corpus accuracy, especially for sparse or noisy references. Test data was viewed during development, so it was not a fully blind holdout. The automatic labels also need an independent sample audit before corpus-wide accuracy can be estimated.

## 5. Reproducibility

The generated reports under `$DATA_ROOT/m3/` include `labels/manual/assembly_report.json`, `labels/automatic/auto_label_report.json`, `official/split_report.json`, `official/feature_report.json` and `official/models-v2/*.json`. The source-table report records **25,000 papers, 411,635 references, 12,647,754 elements, 15,917,059 hierarchy rows, 1,056,340 BibTeX entries and 115,223 predictions**. All five member dataset validation reports passed. The [technical specification](technical_specification.md) describes the data contracts and processing flow.
