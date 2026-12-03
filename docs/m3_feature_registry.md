# M3 Feature Registry v2.0

**Status:** Cleaning policy and feature schema v2.0 used for the official run.
**Implementation:** src/matching/features.py  
**Cleaning policy:** `CLEANING_POLICY_VERSION = 2.0` in `src/matching/cleaning.py`.

Each **FeatureRow** describes one candidate pair **(arxiv_id, citation_key, ref_arxiv_id)** from the same citing publication. It contains partition, feature_schema_version = 2.0, and a values map of **26 numeric features** in the order below. It does **not** contain ground truth or predictions.

## 1. Current features

### Title similarity (8)

| Feature | Meaning |
|---|---|
| title_exact | 1 if both cleaned titles are nonempty and identical. |
| title_jaccard | Jaccard similarity between sets of title tokens. |
| title_edit_similarity | 1 − Levenshtein distance / maximum title length. |
| title_token_set_ratio | RapidFuzz token-set similarity, normalized to [0,1]. |
| title_word_tfidf_cosine | Cosine similarity of word TF-IDF title vectors. |
| title_char_tfidf_cosine | Cosine similarity of character TF-IDF title vectors. |
| title_length_ratio | Shorter cleaned title length / longer title length. |
| title_token_containment | Shared title token count / size of the smaller title-token set. |

### Author similarity (6)

| Feature | Meaning |
|---|---|
| first_author_match | 1 if the first cleaned authors are identical. |
| last_author_match | 1 if the last cleaned authors are identical. |
| author_overlap_count | Number of distinct cleaned author strings shared by both sides. |
| author_jaccard | Jaccard similarity between sets of cleaned authors. |
| author_bib_coverage | Fraction of distinct BibTeX authors present in the reference. |
| author_sequence_similarity | Normalized Levenshtein similarity of author strings joined in original order. |

### Bibliographic and missingness (9)

| Feature | Meaning |
|---|---|
| doi_exact | 1 if both normalized DOI values exist and match. |
| year_exact | 1 if both known publication years match. |
| year_abs_diff | Absolute year difference; 0 if a year is missing. |
| venue_similarity | Token-set similarity between cleaned BibTeX journal and reference venue. |
| bib_title_missing | 1 if cleaned BibTeX title is missing. |
| ref_title_missing | 1 if cleaned reference title is missing. |
| bib_authors_missing | 1 if cleaned BibTeX authors are missing. |
| ref_authors_missing | 1 if cleaned reference authors are missing. |
| year_missing | 1 if either publication year is missing. |

### Interaction features (3)

| Feature | Meaning |
|---|---|
| high_title_author | 1 if title_edit_similarity ≥ 0.90 and author_jaccard ≥ 0.50. |
| exact_title_year_conflict | 1 if titles match exactly but two known years differ. |
| doi_match_title_missing | 1 if DOI matches and at least one title is missing. |

## 2. Input, preprocessing, and missing values

- **Inputs:** BibtexRecord, ReferenceRecord, sorted unique CandidatePairs, and a partition manifest.
- **Title and venue:** shared `normalize_match_text` first converts LaTeX to readable Unicode, applies NFKC and case folding, preserves letters/digits and meaningful operators/symbols (plus, mathematical minus, multiplication, division, comparison, exponent, percent, hash, ampersand, and vertical bar) as tokens, and treats other punctuation as separators. Diacritics and non-Latin scripts are preserved. Raw source values are not changed.
- **Authors:** shared `normalize_match_author` parses BibTeX and natural name order into `family|initials` keys, handles corporate names and common family particles, and preserves diacritics. Author order remains available to sequence features. Names marked as `et al.`/`others` are omitted.
- **DOI:** canonicalize through the existing DOI normalizer (lowercase, remove URL/prefix wrappers); missing or invalid DOI is `None`.
- **Year:** use an explicit publication year only. Missing values are `None`; submission dates are not substituted. The input contract requires an integer year.
- **Reference metadata:** DOI, publication year, and venue must be supplied separately via reference_metadata when available. They are not fields of the current base ReferenceRecord.
- **Missing values:** unavailable similarity values default to 0, with dedicated missing flags above. Do **not** treat ref_submission_date as publication year.
- **Token-set ratio:** uses `rapidfuzz.fuzz.token_set_ratio`, divided by 100 to
  keep the feature range in [0,1]. Empty titles produce 0.

## 3. TF-IDF and output rules

- **Train-only fit:** fit once on the unique cleaned titles of *all training publications across member ranges*. Never fit on valid/test or refit separately per range.
- **Word TF-IDF:** unigrams + bigrams; **char_wb TF-IDF:** character n-grams 3–5. Both use L2-normalized vectors.
- **Output:** one FeatureRow per candidate with exactly these 26 columns in the listed order. Labels are joined downstream, not used to compute features.
- **Validation:** sorted/unique same-publication candidates, 26 numeric values, schema version 2.0, train-only vectorizers, and missing-value rules are covered by tests/matching/test_features.py.
- **No candidates:** keep the original BibTeX entry for downstream no-match prediction, even though it yields no feature row.

The reported labels, features, models, predictions and evaluation reports use cleaning policy 2.0 and feature schema 2.0.

## 4. Why these feature families matter in the current evaluation

Title features compare the same work despite capitalization, LaTeX markup,
token order and minor spelling differences. Word TF-IDF emphasizes informative
terms; character TF-IDF can retain partial similarity when a word is malformed.
Author overlap and coverage add identity evidence when titles are generic or
author lists are shortened. DOI is a strong exact identifier when both sides
provide it. Year and venue are supporting context, while missingness and
interaction flags distinguish absent metadata from conflicting metadata.

The manual candidate analysis compares 765 confirmed pairs with
one highest-rule-score negative candidate per matching query. Median title
Jaccard is **1.000 vs 0.167**, median word TF-IDF title cosine **1.000 vs
0.169**, and median author Jaccard **0.500 vs 0.000**. DOI matches exactly on
**98/765 true pairs** and **0/765** selected hard negatives. Year matches on
**546/765 true pairs** but also **587/765 hard negatives**, so year by itself
is not a reliable discriminator. These are descriptive comparisons on a
high-match manual sample, not ablation results or proof of individual feature
importance. See [M3 evaluation and analysis](m3_evaluation_analysis.md) for
the selection rule, metric denominators and limitations.
