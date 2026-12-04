# M3 model selection and results

## 1. Data and training

The official split contains 25 manually reviewed and 2,495 automatically labeled papers: 2,500 train, 10 valid and 10 test. The manual pool has 815 reviewed BibTeX entries, including 765 confirmed matches and 50 `no_match` entries. Automatic labeling uses a fixed rule calibrated at threshold **0.43** on manual validation; its 41,942 matches are pseudo-labels, not independent human judgments. The combined entry table has 115,223 rows and 42,707 matching pairs.

Candidate generation produced 2,731,544 same-paper pairs with 26 numeric features. Word and character TF-IDF were fit on training publications only. Logistic Regression and Random Forest fit on 136,094 sampled training pairs: 42,214 positives and 93,880 hardest negatives from 2,710,470 train candidates. This reduces the rows used for fitting by 94.98%; valid and test still rank every candidate. No runtime speedup was measured from this reduction.

## 2. Selection rule and validation result

Models were compared first by **overall valid MRR@5**; an exact tie was resolved by **overall valid no-match F1**. Each model's no-match threshold was calibrated on manual valid. MRR@5 averages reciprocal rank only over entries with a confirmed matching reference. No-match F1 evaluates a separate thresholded rejection decision across all entries.

| Model | Valid MRR@5 (264 matches) | Valid no-match F1 (357 entries) | Threshold | Selection |
|---|---:|---:|---:|---|
| Fixed rule | 1.0000 | 0.994595 | 0.43 | Baseline |
| Logistic Regression | **1.0000** | **0.994652** | 0.54 | **Selected** |
| Random Forest | 1.0000 | 0.989247 | 0.30 | Comparator |

The three models tied on validation MRR@5. Logistic Regression won the F1 tie-break by about **0.000058** over the rule. On manual valid (163 entries), its no-match F1 was 1.0000 versus 0.9600 for the other two models. On automatic valid (194 entries), the rule scored 1.0000 and the learned models 0.993789. The rule's advantage there partly reflects agreement with its own pseudo-labels. The small overall F1 difference establishes the selection under the stated rule, not a substantial performance gain.

## 3. Test result and interpretation

| Model | Manual valid MRR@5 (150) | Manual valid no-match F1 (163) | Manual test MRR@5 (152) | Manual test no-match F1 (166) | Overall test MRR@5 (229) |
|---|---:|---:|---:|---:|---:|
| Fixed rule | 1.0000 | 0.9600 | 1.0000 | 1.0000 | 1.0000 |
| Logistic Regression | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| Random Forest | 1.0000 | 0.9600 | 1.0000 | 1.0000 | 1.0000 |

All three models ranked the correct reference first for the 152 manual-test matching entries. All 14 manual-test `no_match` entries were rejected correctly at the selected thresholds. Overall test contains 152 manual and 77 automatic matching queries; all three models also reached overall no-match F1 = 1.0000 over 333 entries.

The manual papers were selected for many matches and are not a random corpus sample. Test data was viewed during development, so it is not a fully blind holdout. Automatic scores additionally depend on rule-generated pseudo-labels. These results support the measured performance on the selected candidate lists; they do not estimate accuracy across every arXiv paper. The [evaluation analysis](m3_evaluation_analysis.md) examines features and specific errors.

## 4. Result artifacts

Numeric sources under `$DATA_ROOT/m3/` are `labels/manual/assembly_report.json`, `labels/automatic/auto_label_report.json`, `official/split_report.json`, `official/feature_report.json` and `official/models-v2/{rule_based,logistic_regression,random_forest}.json`. The [technical specification](technical_specification.md) records the pipeline and output contract.
