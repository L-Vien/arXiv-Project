# M3 evaluation and analysis guide

This guide connects the final M3 results to the lecturer's two grading areas: **ML Pipeline Implementation** (cleaning, labeling, feature engineering, modeling) and **Evaluation & Analysis** (correct MRR, feature justification, interpretation). Generated-output paths below are relative to `$DATA_ROOT/m3/`.

## 1. What is predicted?

For each citing publication, the system takes its parsed BibTeX entries from M2 and its arXiv-keyed references from M1. It generates `(entry, reference)` candidates **within that publication**, cleans the fields consistently, scores 26 features, and ranks up to five references. The final `predictions` table has one row per processed BibTeX entry, `partition`, nullable `groundtruth_arxiv_id` and nullable `cand_1`–`cand_5`. Null candidates fill ranks when a paper has fewer than five references.

The official matching-label count is the number of confirmed **entry–reference pairs**. Our 815 reviewed manual entry rows include 765 such pairs and 50 `no_match` rows retained for coverage and training diagnostics. No-match rows do not satisfy the manual quota or enter MRR's query set. The code checks at least 20 matches in each of the 25 official manual papers and at least 100 per member. The 2,495 automatic papers exceed the 10%-of-remaining-papers requirement; 393 had no match from the heuristic, which is permitted by the lecturer's later Q&A.

## 2. Why the pipeline order matters

1. Review and validate manual labels on a publication-level manual split.
2. Build features for that manual split, then select the **fixed rule-based** auto-label threshold (`0.43`) on manual valid. No learned model provides automatic labels.
3. Automatically label 2,495 different papers, then build the official paper-level train/valid/test split. Each member contributes one manual and one automatic paper to valid and to test.
4. Fit the 26-feature pipeline on training publications only. The word/character TF-IDF vocabularies never fit valid/test. Train Logistic Regression and Random Forest using positive and hardest-negative training pairs; keep the fixed rule baseline.
5. Calibrate each model's no-match threshold on manual valid; compare model rankings on overall valid; export top-five predictions using the chosen model. Test is reported afterward.

The split unit prevents the same citing paper appearing in multiple partitions. The automatic labels are still correlated with the rule baseline, so high accuracy against them is not independent evidence of correctness.

## 3. Metrics and exact denominators

`MRR@5 = (1/|Q|) Σ_q RR@5(q)` for matching entries `Q`; `RR@5(q) = 1/r` if its true reference ranks at position `r` from 1 to 5, else 0. `no_match` is excluded from `Q`, even though it remains an entry row. If `Q` is empty, MRR is undefined. The separate no-match F1 treats rejection as a thresholded decision. It must not be described as the score of the unthresholded `cand_1`–`cand_5` output.

| Partition/source | All evaluated entries | Matching MRR queries | No-match entries |
|---|---:|---:|---:|
| Valid/manual | 163 | 150 | 13 |
| Valid/automatic | 194 | 114 | 80 |
| Valid/overall | 357 | 264 | 93 |
| Test/manual | 166 | 152 | 14 |
| Test/automatic | 167 | 77 | 90 |
| Test/overall | 333 | 229 | 104 |

All three rankers achieve valid and test MRR@5 = **1.0000** on these query sets. On the independently reviewed **manual test**, all 152 matching references rank first. All three have manual-test no-match F1 = **1.0000** at their selected thresholds. These are the exact measured results on the chosen sample; they do not establish expected performance on arbitrary papers.

## 4. Why these features?

The [26-feature registry](m3_feature_registry.md) gives exact definitions. Title similarity handles text variation; author identity helps disambiguate similar titles; DOI is an exact identifier when present; year and venue add context; missingness and interaction flags prevent the model from treating absent metadata as a genuine contradiction. Word/character TF-IDF is fit only on training publications, so this approach uses no external corpus or pretrained model.

For a descriptive check, compare the **765 manually confirmed positive pairs** with **one hardest rule-scored negative candidate per matching query** in the manual candidate matrix. The medians and counts are:

| Feature | True pairs | Hardest negatives | Interpretation |
|---|---:|---:|---|
| Title Jaccard, median | 1.000 | 0.167 | Titles separate these selected pairs strongly. |
| Word TF-IDF title cosine, median | 1.000 | 0.169 | Similar pattern after train-only vectorization. |
| Author Jaccard, median | 0.500 | 0.000 | Authors provide a useful second signal. |
| BibTeX-author coverage, median | 0.700 | 0.000 | Partial author lists can still match. |
| Exact DOI, count | 98/765 | 0/765 | Strong but sparse. |
| Exact year, count | 546/765 | 587/765 | Year alone does not disambiguate hard candidates. |

This is **not** a feature ablation, importance estimate, or random-sample generalization result. The negative set was selected for difficulty, and the manual papers were selected for enough matches. No individual feature can be credited with a measured MRR gain from these data alone.

## 5. Model selection and result interpretation

The [selection note](m3_model_selection.md) records the predeclared rule: maximum overall valid MRR@5, then overall valid no-match F1 on a tie. All three models tie at MRR@5 = 1.0000 over 264 valid matches. Logistic Regression's F1 = 0.994652 narrowly exceeds the rule baseline's 0.994595 and Random Forest's 0.989247. The difference from the rule baseline is only about 0.000058, so the model choice is procedural, not evidence of a substantial improvement. Manual-valid F1 is 1.0000 for Logistic Regression and 0.9600 for the other two; all manual-test F1 values are 1.0000.

The learned models fit 136,094 rows instead of 2,710,470 training candidate rows (94.98% fewer), while valid/test ranking uses full candidates. This is a compute-management design. Without an equal-hardware timing comparison or an ablation, do not claim training is a measured percentage faster or hard-negative selection improves MRR.

## 6. Limits and concrete error analysis

The reviewed test set has only five manual papers, chosen under a high-match quota. Its perfect ranking result is real for these 152 matching entries but may overstate performance on sparse or noisy publications. The test set was viewed during development and is not fully blind. Avoid tuning further against it.

Automatic labels are generated by the rule baseline. For example, automatic-valid paper `2605.00476` and key `Launay:2025lnc` have a pseudo-match to `2502.06783`, even though the BibTeX title refers to another arXiv work (`2512.14649`) absent from that paper's candidate list. This is a pseudo-label quality issue, not a manual-test model failure. It demonstrates how same-author metadata can mislead a heuristic and why automatic-valid/test scores should be marked as **agreement with pseudo-labels**. A future audit should randomly review automatic matches and no-match entries before making corpus-wide accuracy claims.

One manual-valid `no_match` (`2608.02508 / wu2020rag`) has a title and year similar to reference `2005.11401` but a different author. The rule and forest classify it as a match at their selected thresholds, whereas Logistic Regression agrees with the current manual review. This illustrates why author signals and explicit no-match assessment matter. Human review should resolve disputed labels before any final accuracy interpretation.

## 7. Reproducibility and submission evidence

The result reports are `labels/manual/assembly_report.json`, `labels/automatic/auto_label_report.json`, `official/split_report.json`, `official/feature_report.json` and `official/models-v2/*.json`. The `official/source_tables/source_report.json` records **25,000 papers, 411,635 references, 12,647,754 elements, 15,917,059 hierarchy rows, 1,056,340 BibTeX entries and 115,223 predictions**. All five `member_dataset_validation.json` reports have `passed: true`.

The [official M3 statement](https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/matching/) is the authoritative rubric. The teacher's later Q&A clarifies that manual quotas and MRR count **confirmed matching pairs**, while an entry without a reference is not a valid MRR sample. Documenting this distinction, the feature rationale, the validation-based selection rule and the pseudo-label limitation directly supports the Evaluation & Analysis criterion.

| Rubric area | Final evidence | Presentation focus |
|---|---|---|
| ML pipeline implementation | Cleaning and 26-feature definitions in the [feature registry](m3_feature_registry.md); manual quota and rule-based automatic-label reports; train-only TF-IDF, three model reports, exported predictions and six validated Parquet tables | Show the order of labeling, splitting, feature generation, model fitting and ranking. |
| Evaluation & Analysis | Exact match-only MRR formula and denominators above; manual/automatic comparison; feature rationale and descriptive hard-negative analysis; validation-based model selection and concrete pseudo-label limitation | Put the comparison, formula, scope and limitation visibly on the poster. |
| Data and reproducibility | Publication split report, per-member quotas, CLI workflow, versioned feature/cleaning schemas, five passing member validations and measured Parquet row counts | Link the dataset card and the six Parquet configurations. |

No score can be guaranteed by documentation alone. The strongest defensible presentation explains **what was measured, on which entries, why the model was selected, and what the result does not establish**.
