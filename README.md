# arXiv Project

An end-to-end data science project that builds an arXiv corpus, parses paper sources, and matches BibTeX citations to arXiv references.

## Milestones

| Milestone | Work | Main entry point |
|---|---|---|
| M1 — Crawling | Discover assigned papers and versions, download sources, collect metadata and references. | **src.crawling.pipeline** |
| M2 — Parsing | Parse LaTeX sources, build document hierarchy, normalize elements and BibTeX. | **src.parsing.cli** |
| M3 — Matching | Label citations, engineer candidate features, train and evaluate rankers, export predictions. | **src.matching** |

The repository contains source code, tests, small input definitions, and documentation. Crawled data, labels, models, logs, and Parquet outputs belong outside the repository.

## Setup

Requirements: Python 3.12 and Git.

~~~bash
git clone https://github.com/L-Vien/arXiv-Project.git
cd arXiv-Project

python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
~~~

Set a data directory outside the repository. The commands below assume the project and data directories are siblings:

~~~bash
DATA_ROOT=../data
mkdir -p "$DATA_ROOT"
~~~

Run commands from the repository root with the virtual environment activated. Use --help on an entry point to see all options.

## M1 — Crawling

The tracked input/member_ranges.csv defines the five assigned ranges. Set a Semantic Scholar API key to collect references:

~~~bash
export SEMANTIC_SCHOLAR_API_KEY=YOUR_KEY
~~~

Run all assigned ranges:

~~~bash
python -m src.crawling.pipeline --ranges-file input/member_ranges.csv --output-dir "$DATA_ROOT/m1/runs/full" --corpus-dir "$DATA_ROOT/corpus"
~~~

To resume an interrupted run, repeat the same command and add --resume. See src.crawling.pipeline --help for range, ID-list, and resource options.

## M2 — Parsing

Parse the local M1 corpus:

~~~bash
python -m src.parsing.cli --corpus-dir "$DATA_ROOT/corpus" --output-dir "$DATA_ROOT/m2" --all
~~~

Use --dry-run to inspect the selected publications before parsing. M3 reads the enriched M1 metadata and references under m1/range-XX/ and standardized M2 tables under m2/range-XX/; see input/input_manifest.json for the input layout. The parsing input under corpus/ is a separate snapshot.

## M3 — Matching

Complete and validate reviewed manual labels first, then assemble all five member bundles with `python -m src.matching.assemble_manual` before building features. The manual labeling workflow and full run sequence are in [src/matching/README.md](src/matching/README.md).

M3 reads metadata and references from `$DATA_ROOT/m1/` and parsed BibTeX from `$DATA_ROOT/m2/`. Set both paths to the data used for the reported results.

Build features for the manual split, then run the rule-based baseline. Select the automatic-label threshold on manual validation before generating automatic labels. The selected threshold is **0.43**; the command reads it from the evaluation report.

The rule-based baseline writes the threshold selected on manual validation. Read that value from its report for the automatic-labeling run:

~~~bash
python -m src.matching.pipeline build-features --data-root "$DATA_ROOT" --partition-manifest "$DATA_ROOT/m3/manifests/partition_manifest.csv" --output-dir "$DATA_ROOT/m3/features"
python -m src.matching.baseline --data-root "$DATA_ROOT" --model-type rule_based
AUTO_LABEL_THRESHOLD=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["threshold"])' "$DATA_ROOT/m3/evaluation-reports/baseline_rule_based.json")
python -m src.matching.auto_label --data-root "$DATA_ROOT" --threshold "$AUTO_LABEL_THRESHOLD"
python -m src.matching.official_split --data-root "$DATA_ROOT"
~~~

Build features for the official split, fit the three rankers, and export predictions using the model selected on validation. The selected model is `logistic_regression`:

~~~bash
python -m src.matching.pipeline build-features --data-root "$DATA_ROOT" --partition-manifest "$DATA_ROOT/m3/official/partition_manifest.csv" --output-dir "$DATA_ROOT/m3/official/features" --json-output "$DATA_ROOT/m3/official/feature_report.json"
python -m src.matching.official_model --data-root "$DATA_ROOT" --model-type rule_based
python -m src.matching.official_model --data-root "$DATA_ROOT" --model-type logistic_regression
python -m src.matching.official_model --data-root "$DATA_ROOT" --model-type random_forest
SELECTED_MODEL=logistic_regression
python -m src.matching.official_predictions --data-root "$DATA_ROOT" --model "$DATA_ROOT/m3/official/models-v2/$SELECTED_MODEL.joblib"
~~~

Export the six tables, create the group Parquet package, then create and validate one range-scoped package per member:

~~~bash
python -m src.matching.official_dataset --data-root "$DATA_ROOT" --output-root "$DATA_ROOT/m3/official/source_tables"
python -m src.matching.official_group_dataset --data-root "$DATA_ROOT" --source-root "$DATA_ROOT/m3/official/source_tables" --output-root "$DATA_ROOT/m3/official/group_dataset-final"
python -m src.matching.official_package --data-root "$DATA_ROOT" --input-root "$DATA_ROOT/m3/official/group_dataset-final/data" --output-root "$DATA_ROOT/m3/official/member_datasets-final"
~~~

The dataset has **25,000 papers, 411,635 references, 12,647,754 elements, 15,917,059 hierarchy rows, 1,056,340 BibTeX entries, and 115,223 predictions**. All five member packages passed local validation. The six Parquet configurations and dataset cards are in `group_dataset-final/` and `member_datasets-final/`.

**Logistic Regression** was selected by the documented overall-validation no-match F1 tie-break after all three models achieved validation MRR@5 = 1.0. Its manual-test MRR@5 is **1.0 on 152 confirmed matches** and manual-test no-match F1 is **1.0 on 166 reviewed entries**. These scores describe the selected papers, not full-corpus accuracy. The report records `mrr_queries` separately from all `queries`; no-match entries enter neither MRR nor the manual matching-label quota. See the [model-selection note](docs/m3_model_selection.md) and [evaluation analysis](docs/m3_evaluation_analysis.md).

## Features and labels

Each feature row represents one BibTeX–reference candidate pair from the same citing paper. The current feature schema contains 26 numeric features: 8 title, 6 author, 9 bibliographic/missingness, and 3 interaction features. TF-IDF vectorizers are fit on training publications only. See the [feature registry](docs/m3_feature_registry.md) for definitions and cleaning rules.

Each label belongs to one BibTeX citation:

- **match**: groundtruth_arxiv_id contains the correct reference ID.
- **no_match**: no matching arXiv reference exists; ground truth is null.
- **uncertain**: temporary manual-review status; exclude it from training and evaluation.

The course's manual-label quota counts confirmed **matching pairs**, not reviewed `no_match` entries: at least 20 matches in each of five official publications per member, and at least 100 matches per member. Keep reviewed `no_match` rows in the internal entry table for coverage and all-negative candidate rows; exclude them from the quota and MRR@5 query set. The final-label and official-split commands enforce the quota.

Manual labels are reviewed. Automatic labels are heuristic pseudo-labels and are not independent ground truth. See the [M3 specification](docs/m3_matching_spec.md), [feature registry](docs/m3_feature_registry.md), [model-selection note](docs/m3_model_selection.md), and [evaluation analysis](docs/m3_evaluation_analysis.md).

## Tests and documentation

Run tests with:

~~~bash
python -m pytest
~~~

- M1 design: [docs/technical_specification.md](docs/technical_specification.md)
- M3 feature definitions: [docs/m3_feature_registry.md](docs/m3_feature_registry.md)
- M3 labeling and execution guide: [src/matching/README.md](src/matching/README.md)
- M3 specification: [docs/m3_matching_spec.md](docs/m3_matching_spec.md)
