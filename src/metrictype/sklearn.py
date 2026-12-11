"""Opt-in capture of actual binary probability evaluation settings."""
from __future__ import annotations

from dataclasses import replace
from importlib import import_module
from math import isfinite
from numbers import Real
from typing import Any, Iterable

from .collection import MetricCollection
from .model import Metric, MetricContext, fingerprint
from .registry import standard_registry


def _backend() -> Any:
    try:
        sklearn = import_module("sklearn")
        metrics = import_module("sklearn.metrics")
    except ImportError as exc:
        raise ImportError("Install the optional adapter: pip install 'metrictype[sklearn]'") from exc
    return sklearn.__version__, metrics


def _binary_values(values: Iterable[Any]) -> list[int]:
    labels = []
    for value in values:
        if not isinstance(value, Real) or value not in (0, 1):
            raise ValueError("Targets must be a one-dimensional sequence of binary labels (0 or 1)")
        labels.append(1 if value == 1 else 0)
    return labels


def _probability(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError("Probabilities and threshold must be real numbers")
    result = float(value)
    if not isfinite(result) or not 0 <= result <= 1:
        raise ValueError("Probabilities and threshold must be finite and in [0, 1]")
    return result if result != 0 else 0.0


def evaluate_binary(
    y_true: Iterable[Any],
    probabilities: Iterable[Any],
    *,
    context: MetricContext,
    threshold: float = 0.5,
    zero_division: int = 0,
    sample_ids: Iterable[str] | None = None,
    fingerprint_targets: bool = False,
) -> MetricCollection:
    """Evaluate four metrics using captured settings, not arbitrary code tracing.

    Probabilities refer to class 1. Predictions use >= threshold. No weights
    or preprocessing. Optional input digests are order-sensitive and local.
    """
    if not isinstance(context, MetricContext):
        raise ValueError("context must be a MetricContext")
    fields = context.to_dict()
    if any(key.startswith("capture.") or key == "positive_class" for key in fields):
        raise ValueError("capture.* and positive_class are reserved for measured settings")
    if type(zero_division) is not int or zero_division not in (0, 1):
        raise ValueError("zero_division must be 0 or 1")
    if type(fingerprint_targets) is not bool:
        raise ValueError("fingerprint_targets must be a boolean")
    cutoff = _probability(threshold)
    labels = _binary_values(y_true)
    scores = [_probability(value) for value in probabilities]
    if not labels or len(labels) != len(scores):
        raise ValueError("Targets and probabilities must have the same non-zero length")
    captured = {
        "capture.adapter": "sklearn-binary-v1",
        "capture.threshold": str(cutoff),
        "capture.threshold_operator": ">=",
        "capture.score_class": "1",
        "capture.sample_count": str(len(labels)),
        "capture.sample_weight": "none",
    }
    if sample_ids is not None:
        ids = list(sample_ids)
        if len(ids) != len(labels) or any(not isinstance(i, str) or not i.strip() for i in ids):
            raise ValueError("sample_ids must contain one non-empty string per observation")
        if len(set(ids)) != len(ids):
            raise ValueError("sample_ids must be unique")
        captured["capture.sample_ids_sha256"] = fingerprint({"format": "ordered-ids-v1", "ids": ids})
    if fingerprint_targets:
        captured["capture.targets_sha256"] = fingerprint({"format": "binary-targets-v1", "targets": labels})

    version, metrics = _backend()
    captured["capture.library_version"] = version
    predictions = [int(value >= cutoff) for value in scores]
    registry = standard_registry()
    common = {**fields, **captured}
    accuracy = registry.get("accuracy", aggregation="identity")
    observations = {
        "accuracy": Metric(float(metrics.accuracy_score(labels, predictions, normalize=True)),
                           replace(accuracy, definition_id="sklearn.metrics.accuracy_score"),
                           MetricContext({**common, "capture.normalize": "true"}),
                           sample_count=len(labels))
    }
    for key, name, fn in (
        ("precision", "precision", metrics.precision_score),
        ("recall", "recall", metrics.recall_score),
        ("f1", "f1_score", metrics.f1_score),
    ):
        definition = registry.get(name, aggregation="binary")
        value = fn(labels, predictions, average="binary", pos_label=1, zero_division=zero_division)
        observations[key] = Metric(float(value), replace(definition, definition_id=f"sklearn.metrics.{fn.__name__}"),
                                   MetricContext({**common, "positive_class": "1",
                                                  "capture.zero_division": str(zero_division)}),
                                   sample_count=len(labels))
    return MetricCollection(observations)
