"""Capture actual sample selection and supported pipeline configuration."""
from __future__ import annotations

from dataclasses import replace
from importlib import import_module
from math import isfinite, isnan
from numbers import Integral, Real
from typing import Any, Callable, Iterable

from .collection import MetricCollection
from .model import Metric, MetricContext, _label, canonical, fingerprint
from .sklearn import _labels, _weights, capture_metric


def _config_value(value: Any) -> Any:
    """Canonical representation for the small supported configuration domain."""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        v = float(value)
        if isnan(v):
            return {"float": "nan"}
        if not isfinite(v):
            return {"float": "inf" if v > 0 else "-inf"}
        return v
    if isinstance(value, (tuple, list)):
        return [_config_value(v) for v in value]
    raise ValueError(f"Unsupported preprocessing parameter type: {type(value).__name__}")


def _pipeline_config(pipeline: Any) -> dict[str, str]:
    """Record configuration, deliberately excluding estimator and fitted state."""
    pipeline_type = import_module("sklearn.pipeline").Pipeline
    preprocessing = import_module("sklearn.preprocessing")
    impute = import_module("sklearn.impute")
    allowed = (preprocessing.StandardScaler, preprocessing.MinMaxScaler,
               preprocessing.RobustScaler, preprocessing.Binarizer, impute.SimpleImputer)
    if type(pipeline) is not pipeline_type or not pipeline.steps:
        raise ValueError("Expected a non-empty sklearn Pipeline")
    fields = {"capture.preprocessing.steps": str(len(pipeline.steps) - 1)}
    for index, (name, step) in enumerate(pipeline.steps[:-1]):
        prefix = f"capture.preprocessing.{index}"
        fields[f"{prefix}.name"] = name
        if step is None or (isinstance(step, str) and step == "passthrough"):
            fields[f"{prefix}.class"] = "passthrough"
            continue
        if type(step) not in allowed:
            raise ValueError(f"Unsupported preprocessing step: {name}; use a supported transformer")
        fields[f"{prefix}.class"] = type(step).__name__
        for key, value in sorted(step.get_params(deep=False).items()):
            fields[f"{prefix}.{key}"] = canonical(_config_value(value))
    return fields


class EvaluationRun:
    """Record several metrics over one actual, aligned selection.

    Source arrays are copied and selected once; no raw data is exported.
    Each record uses the same selected targets, predictions and weights.
    """

    def __init__(self, y_true: Iterable[Any], y_pred: Iterable[Any], *,
                 context: MetricContext, indices: Iterable[int] | None = None,
                 sample_ids: Iterable[str] | None = None,
                 sample_weight: Iterable[Any] | None = None,
                 fingerprint_targets: bool = False) -> None:
        if not isinstance(context, MetricContext):
            raise ValueError("context must be a MetricContext")
        if any(k.startswith("capture.") or k == "positive_class" for k, _ in context.entries):
            raise ValueError("capture.* and positive_class are reserved")
        if type(fingerprint_targets) is not bool:
            raise ValueError("fingerprint_targets must be a boolean")
        targets, predictions = _labels(y_true), _labels(y_pred)
        count = len(targets)
        if not count or len(predictions) != count:
            raise ValueError("Targets and predictions must have the same non-zero length")
        positions = list(range(count)) if indices is None else list(indices)
        if (not positions or any(isinstance(i, bool) or not isinstance(i, Integral)
                                 or not 0 <= i < count for i in positions)
                or len(set(positions)) != len(positions)):
            raise ValueError("Selection requires non-empty, unique, in-range integer positions")
        positions = [int(i) for i in positions]
        ids = None if sample_ids is None else list(sample_ids)
        if ids is not None and (len(ids) != count or any(not isinstance(i, str) or not i.strip() for i in ids)
                                or len(set(ids)) != count):
            raise ValueError("Source sample IDs must be unique non-empty strings aligned to inputs")
        weights = _weights(sample_weight, count)
        self._targets = tuple(targets[i] for i in positions)
        self._predictions = tuple(predictions[i] for i in positions)
        self._ids = None if ids is None else tuple(ids[i] for i in positions)
        self._weights = None if weights is None else tuple(weights[i] for i in positions)
        if self._weights is not None and sum(self._weights) <= 0:
            raise ValueError("Selected weights must have a positive sum")
        self._context = context
        self._fingerprint_targets = fingerprint_targets
        self._capture = {
            "capture.selection.source_count": str(count),
            "capture.selection.positions_sha256": fingerprint({"format": "positions-v1", "positions": positions}),
        }
        self._metrics: dict[str, Metric] = {}

    @classmethod
    def from_pipeline(cls, pipeline: Any, X: Any, y_true: Iterable[Any], *,
                      context: MetricContext, indices: Iterable[int] | None = None,
                      sample_ids: Iterable[str] | None = None,
                      sample_weight: Iterable[Any] | None = None,
                      fingerprint_targets: bool = False) -> EvaluationRun:
        """Run predict on the complete input, then select rows for evaluation.

        Supported preprocessing configuration is read before and after predict.
        Neither fitted transformer state nor final estimator parameters are
        compared; a changed model is the intended experiment variable.
        """
        config = _pipeline_config(pipeline)
        predictions = pipeline.predict(X)
        if config != _pipeline_config(pipeline):
            raise ValueError("Preprocessing configuration changed during predict")
        run = cls(y_true, predictions, context=context, indices=indices,
                  sample_ids=sample_ids, sample_weight=sample_weight,
                  fingerprint_targets=fingerprint_targets)
        run._capture.update(config)
        return run

    def record(self, key: str, metric: Callable[..., Any], **kwargs: Any) -> Metric:
        _label(key, "metric key")
        if key in self._metrics:
            raise ValueError(f"Metric key already recorded: {key}")
        if {"context", "sample_ids", "sample_weight", "fingerprint_targets"} & kwargs.keys():
            raise ValueError("Selection, context and weights are set on the evaluation run")
        observation = capture_metric(metric, self._targets, self._predictions,
                                     context=self._context, sample_ids=self._ids,
                                     sample_weight=self._weights,
                                     fingerprint_targets=self._fingerprint_targets, **kwargs)
        observation = replace(observation, context=MetricContext({
            **observation.context.to_dict(), **self._capture,
        }))
        self._metrics[key] = observation
        return observation

    def report(self) -> MetricCollection:
        return MetricCollection(self._metrics)
