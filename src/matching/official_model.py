"""Train M3 models on the combined manual and automatic publication split."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib

from .baseline import (
    RuleBasedRanker,
    _collect_scores,
    _evaluate_scores,
    _select_threshold,
    load_feature_rows,
)
from .contracts import FeatureRow, LabelSource, LabelStatus, Partition
from .cleaning import CLEANING_POLICY_VERSION
from .modeling import ModelType, train_supervised_ranker
from .pipeline import load_manual_labels, load_partition_manifest
from .ranking import rule_based_score

ROOT = Path(__file__).resolve().parents[2]


def sample_training_rows(
    features_root: Path, labels: list, manifest: dict
) -> tuple[list[FeatureRow], dict[str, int]]:
    """Keep each positive and the hardest negative for each training citation."""
    training_labels = {
        (label.arxiv_id, label.citation_key): label
        for label in labels
        if manifest[label.arxiv_id].partition is Partition.TRAIN
    }
    positives: dict[tuple[str, str], FeatureRow] = {}
    negatives: dict[tuple[str, str], tuple[float, FeatureRow]] = {}
    candidates = 0
    for path in sorted((features_root / "train").glob("range-*.jsonl")):
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                payload = json.loads(line)
                query = (payload["arxiv_id"], payload["citation_key"])
                label = training_labels.get(query)
                if label is None:
                    continue
                candidates += 1
                row = FeatureRow(
                    arxiv_id=payload["arxiv_id"],
                    citation_key=payload["citation_key"],
                    ref_arxiv_id=payload["ref_arxiv_id"],
                    partition=payload["partition"],
                    feature_schema_version=payload["feature_schema_version"],
                    values=payload["values"],
                )
                if (
                    label.status is LabelStatus.MATCH
                    and row.ref_arxiv_id == label.groundtruth_arxiv_id
                ):
                    positives[query] = row
                else:
                    score = rule_based_score(row.values)
                    old = negatives.get(query)
                    if old is None or (score, row.ref_arxiv_id) > (
                        old[0],
                        old[1].ref_arxiv_id,
                    ):
                        negatives[query] = (score, row)
    expected_positives = {
        query
        for query, label in training_labels.items()
        if label.status is LabelStatus.MATCH
    }
    if expected_positives != set(positives):
        raise ValueError(
            f"training match candidates missing: {len(expected_positives - set(positives))}"
        )
    rows = list(positives.values()) + [item[1] for item in negatives.values()]
    counts = {
        "candidate_rows": candidates,
        "sampled_rows": len(rows),
        "positives": len(positives),
        "hard_negatives": len(negatives),
    }
    return rows, counts


def run(data_root: Path, model_type: ModelType, output_dir: Path) -> dict[str, object]:
    m3 = data_root / "m3"
    official = m3 / "official"
    manifest = load_partition_manifest(official / "partition_manifest.csv")
    labels = load_manual_labels(official / "labels_modeling.csv", manifest)
    features_root = official / "features"
    if model_type == "rule_based":
        model = RuleBasedRanker()
        train_counts = None
    else:
        train, train_counts = sample_training_rows(features_root, labels, manifest)
        model = train_supervised_ranker(
            train, labels, model_type=model_type, random_state=42
        )
    valid_features = load_feature_rows(features_root, Partition.VALID)
    test_features = load_feature_rows(features_root, Partition.TEST)

    def by_source(
        partition: Partition, features: list[FeatureRow], source: LabelSource
    ):
        source_labels = [label for label in labels if label.label_source is source]
        return _collect_scores(model, features, partition, source_labels, manifest)

    manual_valid = by_source(Partition.VALID, valid_features, LabelSource.MANUAL)
    threshold = _select_threshold(manual_valid)
    report = {
        "model_type": model_type,
        "cleaning_policy_version": CLEANING_POLICY_VERSION,
        "feature_schema_version": model.feature_schema_version,
        "training": train_counts,
        "negative_sampling": "one highest rule-score negative per labeled training citation"
        if train_counts
        else None,
        "threshold": threshold,
        "threshold_selected_on": "manual valid",
        "valid": {
            source.value: _evaluate_scores(
                by_source(Partition.VALID, valid_features, source), threshold
            )
            for source in LabelSource
        },
        "test": {
            source.value: _evaluate_scores(
                by_source(Partition.TEST, test_features, source), threshold
            )
            for source in LabelSource
        },
    }
    report["valid"]["overall"] = _evaluate_scores(
        _collect_scores(model, valid_features, Partition.VALID, labels, manifest),
        threshold,
    )
    report["test"]["overall"] = _evaluate_scores(
        _collect_scores(model, test_features, Partition.TEST, labels, manifest),
        threshold,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, output_dir / f"{model_type}.joblib")
    (output_dir / f"{model_type}.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT.parent / "data")
    parser.add_argument(
        "--model-type",
        choices=("rule_based", "logistic_regression", "random_forest"),
        required=True,
    )
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    output = args.output_dir or args.data_root / "m3/official/models-v2"
    print(json.dumps(run(args.data_root, args.model_type, output), indent=2))


if __name__ == "__main__":
    main()
