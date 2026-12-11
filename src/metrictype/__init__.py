"""Semantic types for numerical metrics."""
from .model import ContextState, Direction, Metric, MetricContext, MetricType, Scale
from .compatibility import (
    BENCHMARK, STRICT, TEMPORAL, CompatibilityPolicy, CompatibilityResult, Diagnostic, Status, compare,
)
from .operations import DerivedValue, SemanticError, aggregate_mean, change, convert
from .registry import MetricRegistry, standard_registry
from .collection import CollectionReport, MetricCollection, MetricContract, MetricRequirement, ReportEntry

from .lint import Finding, LintReport, Severity, lint, lint_document
from .diff import EvaluationDiff, diff_evaluations, evaluation_fingerprint
from .evaluation import EvaluationRun

__version__ = "0.1.0"
__all__ = [
    "ContextState", "Direction", "Metric", "MetricContext", "MetricType", "Scale",
    "BENCHMARK", "STRICT", "TEMPORAL", "CompatibilityPolicy", "CompatibilityResult",
    "Diagnostic", "Status", "compare", "DerivedValue", "SemanticError", "aggregate_mean",
    "change", "convert", "MetricRegistry", "standard_registry",
    "Finding", "LintReport", "Severity", "lint", "lint_document",
    "EvaluationRun", "EvaluationDiff", "diff_evaluations", "evaluation_fingerprint",
    "CollectionReport", "MetricCollection", "MetricContract", "MetricRequirement", "ReportEntry",
]
