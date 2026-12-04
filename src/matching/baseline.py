"""Train and evaluate a reusable Milestone 3 baseline model."""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import joblib

from .contracts import FeatureRow, LabelStatus, Partition
from .cleaning import CLEANING_POLICY_VERSION
from .evaluation import evaluate_no_match, mean_reciprocal_rank_at_k
from .features import FEATURE_SCHEMA_VERSION
from .modeling import ModelType, train_supervised_ranker
from .pipeline import load_manual_labels, load_partition_manifest
from .ranking import (
    RuleWeights,
    ScoredCandidate,
    rank_candidate_groups,
    score_with_rule_baseline,
)

PARTITIONS = (Partition.TRAIN, Partition.VALID, Partition.TEST)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_ROOT = PROJECT_ROOT.parent / "data"


class _Ranker(Protocol):
    model_type: str
    feature_schema_version: str

    def score(self, features: list[FeatureRow]) -> list[ScoredCandidate]: ...


@dataclass(frozen=True)
class RuleBasedRanker:
    """Reusable non-trained ranker built from the frozen rule weights."""

    weights: RuleWeights = field(default_factory=RuleWeights)
    model_type: str = "rule_based"
    feature_schema_version: str = FEATURE_SCHEMA_VERSION

    def score(self, features: list[FeatureRow]) -> list[ScoredCandidate]:
        return score_with_rule_baseline(features, weights=self.weights)


@dataclass(frozen=True)
class _PartitionScores:
    labels: list
    ranked_lists: list[list[str]]
    groundtruths: list[str | None]
    best_scores: list[float | None]
    true_no_match: list[bool]
    missing_groundtruth_candidates: int


def load_feature_rows(
    features_root: str | Path, partition: Partition | str
) -> list[FeatureRow]:
    """Load all generated JSONL feature rows for one partition."""

    partition = Partition(partition)
    rows: list[FeatureRow] = []
    partition_root = Path(features_root) / partition.value
    paths = sorted(partition_root.glob("range-*.jsonl"))
    if not paths:
        raise FileNotFoundError(f"no feature JSONL files found in: {partition_root}")
    for path in paths:
        with path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    payload = json.loads(line)
                    if payload.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
                        raise ValueError(
                            "feature schema mismatch: expected "
                            f"{FEATURE_SCHEMA_VERSION}, got "
                            f"{payload.get('feature_schema_version')!r}"
                        )
                    rows.append(
                        FeatureRow(
                            arxiv_id=payload["arxiv_id"],
                            citation_key=payload["citation_key"],
                            ref_arxiv_id=payload["ref_arxiv_id"],
                            partition=payload["partition"],
                            feature_schema_version=payload["feature_schema_version"],
                            values=payload["values"],
                        )
                    )
                except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
                    raise ValueError(
                        f"invalid feature row at {path}:{line_number}"
                    ) from error
    return rows


def _collect_scores(
    model: _Ranker,
    features: list[FeatureRow],
    partition: Partition,
    labels: list,
    manifest: dict,
) -> _PartitionScores:
    scored = model.score(features)
    ranked = rank_candidate_groups(scored, top_k=5)
    labels_for_partition = [
        label for label in labels if manifest[label.arxiv_id].partition is partition
    ]

    score_by_query: dict[tuple[str, str], list[float]] = defaultdict(list)
    candidates_by_query: dict[tuple[str, str], set[str]] = defaultdict(set)
    for item in scored:
        query = (item.arxiv_id, item.citation_key)
        score_by_query[query].append(item.score)
        candidates_by_query[query].add(item.ref_arxiv_id)

    ranked_lists: list[list[str]] = []
    groundtruths: list[str | None] = []
    best_scores: list[float | None] = []
    true_no_match: list[bool] = []
    missing_groundtruth_candidates = 0
    for label in labels_for_partition:
        query = (label.arxiv_id, label.citation_key)
        ranked_lists.append(
            [candidate.ref_arxiv_id for candidate in ranked.get(query, [])]
        )
        groundtruths.append(label.groundtruth_arxiv_id)
        scores = score_by_query.get(query, [])
        best_scores.append(max(scores) if scores else None)
        true_no_match.append(label.status is LabelStatus.NO_MATCH)
        if (
            label.status is LabelStatus.MATCH
            and label.groundtruth_arxiv_id not in candidates_by_query.get(query, set())
        ):
            missing_groundtruth_candidates += 1

    return _PartitionScores(
        labels=labels_for_partition,
        ranked_lists=ranked_lists,
        groundtruths=groundtruths,
        best_scores=best_scores,
        true_no_match=true_no_match,
        missing_groundtruth_candidates=missing_groundtruth_candidates,
    )


def _evaluate_scores(scores: _PartitionScores, threshold: float) -> dict[str, object]:
    if any(label.status is LabelStatus.UNCERTAIN for label in scores.labels):
        raise ValueError("uncertain labels cannot be evaluated")

    mrr_queries = sum(groundtruth is not None for groundtruth in scores.groundtruths)
    mrr = (
        mean_reciprocal_rank_at_k(scores.ranked_lists, scores.groundtruths, k=5)
        if mrr_queries
        else None
    )
    no_match = evaluate_no_match(
        scores.true_no_match,
        scores.best_scores,
        threshold=threshold,
    )
    return {
        "queries": len(scores.labels),
        "mrr_queries": mrr_queries,
        "mrr_at_5": mrr,
        "no_match_precision": no_match.precision,
        "no_match_recall": no_match.recall,
        "no_match_f1": no_match.f1,
        "groundtruth_missing_candidates": scores.missing_groundtruth_candidates,
    }


def _select_threshold(scores: _PartitionScores) -> float:
    choices = []
    for index in range(1, 100):
        threshold = index / 100
        metrics = evaluate_no_match(
            scores.true_no_match,
            scores.best_scores,
            threshold=threshold,
        )
        choices.append(
            (
                metrics.f1,
                metrics.precision,
                metrics.recall,
                -threshold,
                threshold,
            )
        )
    return max(choices)[-1]


def run_baseline(
    data_root: str | Path,
    *,
    model_type: ModelType = "logistic_regression",
    random_state: int = 42,
) -> tuple[_Ranker, dict[str, object]]:
    """Run one baseline, select threshold on valid, and evaluate test once."""

    data_root = Path(data_root)
    m3_root = data_root / "m3"
    manifest = load_partition_manifest(m3_root / "manifests/partition_manifest.csv")
    labels = load_manual_labels(
        m3_root / "labels/manual/labels_manual_modeling.csv",
        manifest,
    )
    features_root = m3_root / "features"
    features = {
        partition: load_feature_rows(features_root, partition)
        for partition in PARTITIONS
    }
    if model_type == "rule_based":
        model: _Ranker = RuleBasedRanker()
    else:
        model = train_supervised_ranker(
            features[Partition.TRAIN],
            labels,
            model_type=model_type,
            random_state=random_state,
        )
    valid_scores = _collect_scores(
        model, features[Partition.VALID], Partition.VALID, labels, manifest
    )
    test_scores = _collect_scores(
        model, features[Partition.TEST], Partition.TEST, labels, manifest
    )
    threshold = _select_threshold(valid_scores)
    report = {
        "model_type": model.model_type,
        "training": model_type != "rule_based",
        "cleaning_policy_version": CLEANING_POLICY_VERSION,
        "feature_schema_version": model.feature_schema_version,
        "threshold_selected_on": "valid",
        "threshold": threshold,
        "labels": len(labels),
        "feature_counts": {
            partition.value: len(features[partition]) for partition in PARTITIONS
        },
        "valid": _evaluate_scores(valid_scores, threshold),
        "test": _evaluate_scores(test_scores, threshold),
    }
    return model, report


def _default_path(data_root: Path, kind: str, model_type: ModelType) -> Path:
    return (
        data_root
        / "m3"
        / kind
        / f"baseline_{model_type}.{'joblib' if kind == 'models' else 'json'}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    default_data_root = Path(os.environ.get("M3_DATA_ROOT", DEFAULT_DATA_ROOT))
    parser.add_argument(
        "--data-root",
        type=Path,
        default=default_data_root,
        help=f"M1/M2/M3 root (default: {default_data_root})",
    )
    parser.add_argument(
        "--model-type",
        choices=("rule_based", "logistic_regression", "random_forest"),
        default="logistic_regression",
    )
    parser.add_argument("--random-state", type=int, default=42)
    parser.add_argument("--model-output", type=Path)
    parser.add_argument("--report-output", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    model, report = run_baseline(
        args.data_root,
        model_type=args.model_type,
        random_state=args.random_state,
    )
    model_path = args.model_output or _default_path(
        args.data_root, "models", args.model_type
    )
    report_path = args.report_output or _default_path(
        args.data_root, "evaluation-reports", args.model_type
    )
    model_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_path)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"model saved to: {model_path}")
    print(f"report saved to: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
