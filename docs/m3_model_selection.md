# Milestone 3 model selection

## Selection rule

Use validation `MRR@5` as the primary metric because the matching requirement
asks for the correct reference as high as possible in a ranked top-five list.
Use overall validation no-match F1 only to break an exact MRR tie. Do not use
test metrics to choose the model or tune its threshold. Thresholds are selected
on the manual validation labels by `official_model.py`.

The overall validation scores combine the manual and automatic validation
entries. Automatic labels are heuristic pseudo-labels, so their separate scores
are reported as diagnostic evidence, not independent proof of model accuracy.

## Validation comparison

| Model | Overall valid MRR@5 | Overall valid no-match F1 |
|---|---:|---:|
| Logistic Regression | 0.402174 | 0.993166 |
| Rule-based | 0.402174 | 0.988713 |
| Random Forest | 0.400815 | 0.997722 |

Logistic Regression and the rule-based baseline tie on the primary metric.
Logistic Regression has the higher no-match F1 among that tied pair, so it is
the selected model. Random Forest's higher F1 does not outweigh its lower
primary validation MRR@5 under this rule.

## Test results after selection

| Model | Overall test MRR@5 | Overall test no-match F1 |
|---|---:|---:|
| Logistic Regression | 0.563272 | 0.942761 |
| Rule-based | 0.562500 | 0.897436 |
| Random Forest | 0.557870 | 0.936455 |

These test scores are reported after the validation-based choice and are not
part of the selection rule. The team had previously viewed test results while
comparing the models, so this test set should not be described as a fully blind
holdout. Treat the test comparison as exploratory if any later decisions were
influenced by those results.

The official predictions were generated with
`data/m3/official/models-v2/logistic_regression.joblib`.
