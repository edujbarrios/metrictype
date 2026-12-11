"""Opt-in capture of supported scikit-learn metric calls and evaluations."""
from __future__ import annotations

from dataclasses import replace
from importlib import import_module
from inspect import signature
from math import isfinite
from numbers import Integral, Real
from typing import Any, Callable, Iterable

from .collection import MetricCollection
from .model import Metric, MetricContext, canonical, fingerprint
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



def _scalar_label(value: Any) -> int | str:
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, str):
        return str(value)
    raise ValueError("Labels must be integers or strings")


def _labels(values: Iterable[Any]) -> list[int | str]:
    if isinstance(values, (str, bytes)):
        raise ValueError("Expected a sequence of labels, not a string")
    return [_scalar_label(value) for value in values]


def _weights(values: Iterable[Any] | None, count: int) -> list[float] | None:
    if values is None:
        return None
    weights = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError("Sample weights must be finite non-negative real numbers")
        weight = float(value)
        if not isfinite(weight) or weight < 0:
            raise ValueError("Sample weights must be finite non-negative real numbers")
        weights.append(weight if weight != 0 else 0.0)
    if len(weights) != count or not isfinite(sum(weights)) or sum(weights) <= 0:
        raise ValueError("Weights must match the sample count and have a finite positive sum")
    return weights


def capture_metric(
    metric: Callable[..., Any],
    y_true: Iterable[Any],
    y_pred: Iterable[Any],
    *,
    context: MetricContext,
    sample_ids: Iterable[str] | None = None,
    fingerprint_targets: bool = False,
    **kwargs: Any,
) -> Metric:
    """Execute a supported sklearn metric, capturing effective options.

    Supported: accuracy_score (normalized), precision_score, recall_score,
    f1_score with scalar binary/macro/micro/weighted averages. Inputs are
    one-dimensional integer or string labels. No arbitrary callables, tracing
    or upstream inference. Weight digests record the actual ordered weights
    passed to the metric. Supplying weights opts into recording their digest.
    """
    if not isinstance(context, MetricContext):
        raise ValueError("context must be a MetricContext")
    fields = context.to_dict()
    if any(key.startswith("capture.") or key == "positive_class" for key in fields):
        raise ValueError("capture.* and positive_class are reserved for measured settings")
    if type(fingerprint_targets) is not bool:
        raise ValueError("fingerprint_targets must be a boolean")
    version, backend = _backend()
    supported = {
        "accuracy_score": "accuracy",
        "precision_score": "precision",
        "recall_score": "recall",
        "f1_score": "f1_score",
    }
    function = next((name for name in supported if metric is getattr(backend, name)), None)
    if function is None:
        raise ValueError("Unsupported metric callable; use a supported sklearn.metrics function")
    targets, predictions = _labels(y_true), _labels(y_pred)
    if not targets or len(targets) != len(predictions):
        raise ValueError("Targets and predictions must have the same non-zero length")
    types = {type(value) for value in targets + predictions}
    if len(types) != 1:
        raise ValueError("Target and prediction labels must use one common type")
    label_type = next(iter(types))
    # Bind defaults from the actual installed function, not a duplicated defaults table.
    bound = signature(metric).bind(targets, predictions, **kwargs)
    bound.apply_defaults()
    options = dict(bound.arguments)
    options.pop("y_true")
    options.pop("y_pred")
    permitted = {"normalize", "sample_weight"} if function == "accuracy_score" else {
        "labels", "pos_label", "average", "sample_weight", "zero_division",
    }
    if set(options) != permitted:
        raise ValueError("Unsupported metric signature; review the installed scikit-learn version")
    weights = _weights(options["sample_weight"], len(targets))
    options["sample_weight"] = weights
    captured = {
        "capture.adapter": "sklearn-call-v1",
        "capture.library_version": version,
        "capture.sample_count": str(len(targets)),
        "capture.sample_weight": "none" if weights is None else "explicit",
    }
    if weights is not None:
        captured["capture.sample_weight_sha256"] = fingerprint({
            "format": "ordered-float-weights-v1", "weights": [str(w) for w in weights],
        })
    if sample_ids is not None:
        ids = list(sample_ids)
        if len(ids) != len(targets) or any(not isinstance(i, str) or not i.strip() for i in ids):
            raise ValueError("sample_ids must contain one non-empty string per observation")
        if len(set(ids)) != len(ids):
            raise ValueError("sample_ids must be unique")
        captured["capture.sample_ids_sha256"] = fingerprint({"format": "ordered-ids-v1", "ids": ids})
    if fingerprint_targets:
        captured["capture.targets_sha256"] = fingerprint({"format": "scalar-targets-v1", "targets": targets})

    aggregation = "identity"
    if function == "accuracy_score":
        if options["normalize"] is not True:
            raise ValueError("Only normalized accuracy is supported")
        captured["capture.normalize"] = "true"
    else:
        aggregation = options["average"]
        if aggregation not in ("binary", "macro", "micro", "weighted"):
            raise ValueError("Only scalar binary, macro, micro and weighted averages are supported")
        zero = options["zero_division"]
        if not (zero == "warn" or (type(zero) is int and zero in (0, 1))):
            raise ValueError("zero_division must be 'warn', 0 or 1")
        captured["capture.zero_division"] = str(zero)
        if aggregation == "binary":
            positive = _scalar_label(options["pos_label"])
            if type(positive) is not label_type or options["labels"] is not None:
                raise ValueError("Binary averaging requires a matching positive label and no explicit labels list")
            # Preserve type information: integer 1 and string '1' are distinct.
            fields["positive_class"] = str(positive)
            captured["capture.positive_label"] = canonical(positive)
            options["pos_label"] = positive
        else:
            if options["labels"] is None:
                # sklearn infers labels from both arrays. Capture the effective set.
                effective = sorted(set(targets + predictions))
                captured["capture.labels_mode"] = "inferred"
            else:
                effective = _labels(options["labels"])
                if not effective or len(set(effective)) != len(effective) or any(type(v) is not label_type for v in effective):
                    raise ValueError("Explicit labels must be non-empty, unique and match the input label type")
                options["labels"] = effective
                captured["capture.labels_mode"] = "explicit"
            captured["capture.labels"] = canonical(effective)
            # pos_label is ignored by sklearn for non-binary averages.
    result = metric(targets, predictions, **options)
    definition = standard_registry().get(supported[function], aggregation=aggregation)
    return Metric(float(result), replace(definition, definition_id=f"sklearn.metrics.{function}"),
                  MetricContext({**fields, **captured}), sample_count=len(targets))
