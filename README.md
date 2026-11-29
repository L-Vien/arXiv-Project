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

Use --dry-run to inspect the selected publications before parsing. M3 expects frozen M1 data under corpus/range-XX/ and standardized M2 tables under m2/range-XX/; see input/input_manifest.json for the input layout.

## M3 — Matching

Complete and validate reviewed manual labels first. The manual labeling workflow and full run sequence are in [src/matching/README.md](src/matching/README.md).

Build features for the manual split, then run the rule-based baseline. Choose the automatic-label threshold using manual validation only; 0.39 is the current project setting.

~~~bash
python -m src.matching.pipeline build-features --data-root "$DATA_ROOT" --partition-manifest "$DATA_ROOT/m3/manifests/partition_manifest.csv" --output-dir "$DATA_ROOT/m3/features"
python -m src.matching.baseline --data-root "$DATA_ROOT" --model-type rule_based
python -m src.matching.auto_label --data-root "$DATA_ROOT" --threshold 0.39
python -m src.matching.official_split --data-root "$DATA_ROOT"
~~~

Build features for the official split, fit the three rankers, and export predictions using the model selected on validation:

~~~bash
python -m src.matching.pipeline build-features --data-root "$DATA_ROOT" --partition-manifest "$DATA_ROOT/m3/official/partition_manifest.csv" --output-dir "$DATA_ROOT/m3/official/features" --json-output "$DATA_ROOT/m3/official/feature_report.json"
python -m src.matching.official_model --data-root "$DATA_ROOT" --model-type rule_based
python -m src.matching.official_model --data-root "$DATA_ROOT" --model-type logistic_regression
python -m src.matching.official_model --data-root "$DATA_ROOT" --model-type random_forest
python -m src.matching.official_predictions --data-root "$DATA_ROOT" --model "$DATA_ROOT/m3/official/models-v2/logistic_regression.joblib"
~~~

Export the six tables, create the group Parquet package, then create and validate one range-scoped package per member:

~~~bash
python -m src.matching.official_dataset --data-root "$DATA_ROOT" --output-root "$DATA_ROOT/m3/official/source_tables"
python -m src.matching.official_group_dataset --data-root "$DATA_ROOT" --source-root "$DATA_ROOT/m3/official/source_tables" --output-root "$DATA_ROOT/m3/official/group_dataset-final"
python -m src.matching.official_package --data-root "$DATA_ROOT" --input-root "$DATA_ROOT/m3/official/group_dataset-final/data" --output-root "$DATA_ROOT/m3/official/member_datasets-final"
~~~

The model is selected using validation MRR@5; test scores are for final reporting, not model selection. Publish only the member package assigned to you. Do not commit generated data or secrets.

## Features and labels

Each feature row represents one BibTeX–reference candidate pair from the same citing paper. The current feature schema contains 26 numeric features: 8 title, 6 author, 9 bibliographic/missingness, and 3 interaction features. TF-IDF vectorizers are fit on training publications only. See the [feature registry](docs/m3_feature_registry.md) for definitions and cleaning rules.

Each label belongs to one BibTeX citation:

- **match**: groundtruth_arxiv_id contains the correct reference ID.
- **no_match**: no matching arXiv reference exists; ground truth is null.
- **uncertain**: temporary manual-review status; exclude it from training and evaluation.

Manual labels are reviewed. Automatic labels are heuristic pseudo-labels and are not independent ground truth. See the [M3 specification](docs/m3_matching_spec.md) and [model-selection note](docs/m3_model_selection.md).

## Tests and documentation

Run tests with:

~~~bash
python -m pytest
~~~

- M1 design: [docs/technical_specification.md](docs/technical_specification.md)
- M3 feature definitions: [docs/m3_feature_registry.md](docs/m3_feature_registry.md)
- M3 labeling and execution guide: [src/matching/README.md](src/matching/README.md)
- M3 specification: [docs/m3_matching_spec.md](docs/m3_matching_spec.md)
