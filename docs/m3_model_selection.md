# M3 model selection and evaluation

This note reports the final M3 dataset, selection rule and evaluation results. Numeric reports are stored under `$DATA_ROOT/m3/official/`.

## Evaluation contract

For each BibTeX entry, rank only references from the same citing publication. A manual label is a confirmed `(citation_key, ref_arxiv_id)` matching pair. The internal entry table also preserves reviewed `no_match` rows, but these are neither matching labels for the quota nor MRR queries.

Let `Q` contain only entries with a true matching reference. `MRR@5 = (1/|Q|) Σ 1/rank_q`, where reciprocal rank is zero if the match is outside the top five. Reports give `mrr_queries = |Q|`. No-match precision, recall and F1 evaluate a different thresholded decision over all entries. The exported `cand_1`–`cand_5` are rankings, not thresholded decisions.

## Data and experimental order

The publication-level split contains **25 manual + 2,495 automatic papers**: 2,500 train, 10 valid and 10 test. Each member contributes five manual and 499 automatic papers, with one of each in valid and test. The manual pool has **815 reviewed entries = 765 confirmed matches + 50 no-match**. Member confirmed-match counts are 150, 154, 158, 153 and 150; each official paper has at least 20. The automatic pool has **114,408 processed entries**, including **41,942 heuristic matches**. Therefore the 115,223 “labels” in `split_report.json` are entry rows, whereas the internal table has **42,707 matching pairs**.

The automatic annotator is a fixed rule-based matcher specified before training learned models. Its threshold **0.43** was selected using manual valid, then it labeled the automatic papers. It did not use trained Logistic Regression or Random Forest. Among the automatic papers, **393 have no heuristic matches**; they still count as selected papers but contribute no MRR query. Automatic labels are pseudo-labels, not independent human truth.

The feature matrix contains **2,731,544 candidate pairs** and 26 numeric features. Word and character TF-IDF fit on train publications only. Learned models fit on **136,094 sampled rows** (42,214 positive and 93,880 hardest negative) out of **2,710,470 train candidate rows**, a **94.98% reduction in fitting rows**. Valid and test still rank all candidates. This is not a measured runtime speedup.

## Predeclared choice rule

Maximize **overall valid MRR@5**. On an exact tie, maximize **overall valid no-match F1**. No-match F1 gives a secondary preference to correctly reject entries without a matching reference. Each model's threshold is calibrated on **manual valid**. Test results do not choose the model or threshold.

| Model | Valid MRR@5 (264 matches) | Valid no-match F1 (357 entries) | Threshold | Decision |
|---|---:|---:|---:|---|
| Rule-based | 1.0000 | 0.994595 | 0.43 | Baseline |
| Logistic Regression | **1.0000** | **0.994652** | 0.54 | **Selected by tie-break** |
| Random Forest | 1.0000 | 0.989247 | 0.30 | Comparator |

The Logistic Regression–rule F1 difference is only **0.000058** to six decimals. It supports the documented tie-break but not a claim of meaningful superiority. A simpler rule baseline could be defensible if simplicity had been the predeclared tie-break. Revising the rule or adding a model after seeing test outcomes would be exploratory.

The source breakdown explains the near tie: on **manual valid** (163 entries),
Logistic Regression has no-match F1 **1.0000** while the rule and forest have
**0.9600**. On **automatic valid** (194 entries), the rule has **1.0000** and
Logistic Regression and forest have **0.993789**. Because the automatic labels
were produced by the rule, that automatic-valid advantage is agreement with
its own pseudo-labels, not independent proof that the rule is more accurate.

## Results after selection

| Model | Manual valid MRR@5 (150) | Manual valid no-match F1 (163) | Manual test MRR@5 (152) | Manual test no-match F1 (166) | Overall test MRR@5 (229) |
|---|---:|---:|---:|---:|---:|
| Rule-based | 1.0000 | 0.9600 | 1.0000 | 1.0000 | 1.0000 |
| Logistic Regression | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| Random Forest | 1.0000 | 0.9600 | 1.0000 | 1.0000 | 1.0000 |

All **152 manual-test matching queries** are ranked first by each model. The 14 manual-test `no_match` entries are also classified correctly at each selected threshold. Overall test includes 152 manual and 77 automatic matching queries; overall test no-match F1 is 1.0 for all three models over 333 entries. These scores apply to this selected subset and candidate lists. The test data was viewed during development, so it is not a fully blind holdout.

Perfect MRR here does not imply full-corpus accuracy. Manual papers were chosen to obtain many matches and are not a random sample. At least one automatic-valid pseudo-label is demonstrably suspect: paper `2605.00476`, key `Launay:2025lnc`, was matched to `2502.06783` despite a different BibTeX title; the title corresponds to `2512.14649`, which is absent from that citing paper's candidates. This supports auditing automatic labels and reporting manual and automatic scores separately, not changing test labels after model selection.

See the [feature registry](m3_feature_registry.md) and [evaluation analysis](m3_evaluation_analysis.md). Numeric sources under `$DATA_ROOT` are `m3/labels/manual/assembly_report.json`, `m3/labels/automatic/auto_label_report.json`, `m3/official/split_report.json`, `m3/official/feature_report.json`, and `m3/official/models-v2/{rule_based,logistic_regression,random_forest}.json`.
