"""Deterministic linting of result artifacts, without executing producer code."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import Any

from .collection import MetricCollection, MetricContract
from .compatibility import CompatibilityPolicy, Diagnostic, STRICT, _definition_checks
from .model import ContextState, Metric, MetricContext, canonical, factor, load_json
from .registry import MetricRegistry, standard_registry


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


# Severity is assigned to individual diagnostics, not the aggregate status.
_RULES: dict[str, tuple[Severity, str]] = {
    "AGGREGATION_MISMATCH": (Severity.ERROR, "Recompute both values with the same aggregation."),
    "METRIC_DEFINITION_MISMATCH": (Severity.ERROR, "Use the same documented metric definition or keep separate metrics."),
    "DEFINITION_ID_MISMATCH": (Severity.ERROR, "Use the same formula or query version before comparing."),
    "DEFINITION_ID_UNKNOWN": (Severity.WARNING, "Supply the documented formula or query identifier."),
    "AGGREGATION_UNKNOWN": (Severity.WARNING, "Declare the actual aggregation used by the producer."),
    "UNIT_INCOMPATIBLE": (Severity.ERROR, "Use compatible units or separate the measurements."),
    "CONVERSION_REQUIRED": (Severity.INFO, "Convert explicitly before reporting a numerical change."),
    "UNSUPPORTED_OPERATION": (Severity.ERROR, "Use an operation supported by the measurement scale."),
    "CAPTURED_EVALUATION_CHANGED": (Severity.ERROR, "Review the captured evaluation change before attributing differences to the model."),
    "CONTEXT_MISMATCH": (Severity.ERROR, "Align measurement context or use a justified comparison policy."),
    "CONTEXT_MISSING_OR_UNKNOWN": (Severity.WARNING, "Record the missing measurement context."),
    "REQUIRED_CONTEXT_MISSING": (Severity.WARNING, "Record the required measurement context."),
    "CONTEXT_DIFFERENCE_ACKNOWLEDGED": (Severity.WARNING, "Review and explicitly acknowledge the contextual difference."),
    "SAMPLE_COUNT_MISSING": (Severity.WARNING, "Record the number of observations used."),
    "MISSING_METRIC": (Severity.ERROR, "Supply the missing observation or revise the report requirements."),
    "UNEXPECTED_METRIC": (Severity.ERROR, "Declare the metric in the contract or explicitly allow extra metrics."),
    "INVALID_OBSERVATION": (Severity.ERROR, "Correct the invalid value or metadata at its source."),
    "MISSING_METADATA": (Severity.WARNING, "Record the missing field; do not guess its value."),
    "UNKNOWN_DEFINITION": (Severity.WARNING, "Register a custom definition or supply a full typed observation."),
    "CONTEXT_UNDECLARED": (Severity.WARNING, "Declare measurement context and required fields for this custom metric."),
}


@dataclass(frozen=True)
class Finding:
    key: str
    code: str
    field: str
    message: str
    stage: str
    severity: Severity
    hint: str

    def to_dict(self) -> dict[str, str]:
        return {"key": self.key, "code": self.code, "field": self.field,
                "message": self.message, "stage": self.stage,
                "severity": self.severity.value, "hint": self.hint}


def _finding(key: str, diagnostic: Diagnostic, stage: str) -> Finding:
    severity, hint = _RULES[diagnostic.code]
    return Finding(key, diagnostic.code, diagnostic.field, diagnostic.message, stage, severity, hint)


def _issue(key: str, code: str, field: str, message: str, stage: str) -> Finding:
    return _finding(key, Diagnostic(code, field, message), stage)


@dataclass(frozen=True)
class LintReport:
    findings: tuple[Finding, ...]
    metrics_checked: int

    def counts(self) -> dict[str, int]:
        return {level.value: sum(f.severity is level for f in self.findings) for level in Severity}

    def failed(self, fail_on: str = "warning") -> bool:
        if fail_on not in ("warning", "error"):
            raise ValueError("fail_on must be warning or error")
        return any(f.severity is Severity.ERROR or
                   (fail_on == "warning" and f.severity is Severity.WARNING) for f in self.findings)

    def format_text(self) -> str:
        lines = [
            f"{f.stage}/{f.key}: {f.severity.value.upper()} [{f.code}] {f.field}: {f.message}\n"
            f"  Hint: {f.hint}" for f in self.findings
        ]
        counts = self.counts()
        lines.append(f"{self.metrics_checked} metrics checked; {counts['error']} errors, "
                     f"{counts['warning']} warnings, {counts['info']} info")
        return "\n".join(lines)

    def to_dict(self, fail_on: str = "warning") -> dict[str, Any]:
        return {"schema_version": "0.1", "metrics_checked": self.metrics_checked,
                "counts": self.counts(), "failed": self.failed(fail_on), "fail_on": fail_on,
                "findings": [f.to_dict() for f in self.findings]}

    def to_json(self, fail_on: str = "warning") -> str:
        return canonical(self.to_dict(fail_on))

    def format_github(self) -> str:
        """GitHub workflow commands; escape untrusted text and property delimiters."""
        def escape(value: str) -> str:
            return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

        lines = []
        for f in self.findings:
            level = "notice" if f.severity is Severity.INFO else f.severity.value
            title = escape(f.code).replace(":", "%3A").replace(",", "%2C")
            message = escape(f"{f.stage}/{f.key}: {f.field}: {f.message}. Hint: {f.hint}")
            lines.append(f"::{level} title={title}::{message}")
        lines.append(f"{self.metrics_checked} metrics checked")
        return "\n".join(lines)


@dataclass
class _Input:
    metrics: dict[str, Metric]
    keys: set[str]
    findings: list[Finding]


def _audit_metric(key: str, metric: Metric, registry: MetricRegistry, stage: str) -> list[Finding]:
    result = []
    definition = metric.type
    expected_context = set(definition.required_context)
    if definition.namespace == "metrictype":
        try:
            expected = registry.get(definition.name, namespace=definition.namespace,
                                    version=definition.version, aggregation=definition.aggregation)
        except KeyError:
            result.append(_issue(key, "UNKNOWN_DEFINITION", "type", "No matching registered definition", stage))
        else:
            # A registry without a fixed formula identifier does not forbid a producer ID.
            if expected.definition_id is None:
                expected = replace(expected, definition_id=definition.definition_id)
            incompatible, unknown, _, _ = _definition_checks(expected, definition)
            result.extend(_finding(key, d, stage) for d in incompatible + unknown)
            expected_context.update(expected.required_context)
    if definition.aggregation == "unspecified":
        result.append(_issue(key, "AGGREGATION_UNKNOWN", "aggregation", "Aggregation is unspecified", stage))
    context = metric.context.to_dict()
    for field in sorted(expected_context):
        if context.get(field) in (None, ContextState.NOT_APPLICABLE):
            result.append(_issue(key, "REQUIRED_CONTEXT_MISSING", field, "Required context is unknown", stage))
    if definition.namespace != "metrictype" and not expected_context and not context:
        result.append(_issue(key, "CONTEXT_UNDECLARED", "context", "No measurement context declared", stage))
    return result


def _parse(text: str, registry: MetricRegistry, stage: str) -> _Input:
    data = load_json(text)
    compact = data.get("format") == "metrictype-results-v1"
    if compact:
        if set(data) - {"format", "context", "metrics"}:
            raise ValueError("Unexpected compact report fields")
        if not isinstance(data.get("context", {}), dict):
            raise ValueError("Shared context must be an object")
        shared = MetricContext(data.get("context", {})).to_dict()
    elif set(data) == {"schema_version", "metrics"} and data["schema_version"] == "0.1":
        shared = {}
    else:
        raise ValueError("Expected a version 0.1 collection or metrictype-results-v1 report")
    rows = data.get("metrics")
    if not isinstance(rows, dict) or not rows:
        raise ValueError("Expected a non-empty metrics object")
    findings: list[Finding] = []
    metrics: dict[str, Metric] = {}
    for key, row in sorted(rows.items()):
        if not key.strip():
            raise ValueError("Metric keys must not be empty")
        try:
            if not isinstance(row, dict):
                raise ValueError("Observation must be an object")
            if compact:
                if set(row) - {"name", "aggregation", "unit", "value", "context", "sample_count",
                               "definition_id", "version", "namespace"}:
                    raise ValueError("Unexpected compact observation fields")
                missing = [field for field in ("name", "aggregation", "unit", "value")
                           if field not in row or row[field] is None]
                if missing:
                    findings.extend(_issue(key, "MISSING_METADATA", field, "Required field is absent", stage)
                                    for field in missing)
                    continue
                try:
                    definition = registry.get(row["name"], aggregation=row["aggregation"],
                                              namespace=row.get("namespace", "metrictype"),
                                              version=row.get("version", "1"))
                except KeyError:
                    findings.append(_issue(key, "UNKNOWN_DEFINITION", "type",
                                           "No matching registered definition", stage))
                    continue
                try:
                    factor(definition.unit, row["unit"])
                except ValueError as exc:
                    findings.append(_issue(key, "UNIT_INCOMPATIBLE", "unit", str(exc), stage))
                    continue
                if not isinstance(row.get("context", {}), dict):
                    raise ValueError("Observation context must be an object")
                # A local null overrides shared metadata; no value is invented.
                context = MetricContext({**shared, **row.get("context", {})})
                definition = replace(definition, unit=row["unit"],
                                     definition_id=row.get("definition_id", definition.definition_id))
                metric = Metric(row["value"], definition, context, sample_count=row.get("sample_count"))
            else:
                metric = Metric.from_dict(row)
        except (ValueError, TypeError, KeyError) as exc:
            findings.append(_issue(key, "INVALID_OBSERVATION", "metric", str(exc), stage))
            continue
        metrics[key] = metric
        findings.extend(_audit_metric(key, metric, registry, stage))
    return _Input(metrics, set(rows), findings)


def lint_document(text: str, *, baseline: str | None = None, contract: MetricContract | None = None,
                  policy: CompatibilityPolicy = STRICT, registry: MetricRegistry | None = None) -> LintReport:
    """Lint individual observations plus optional baseline and contract.

    Malformed whole documents raise ValueError; invalid individual observations
    become findings, allowing the rest of the report to be checked.
    """
    registry = registry if registry is not None else standard_registry()
    candidate = _parse(text, registry, "candidate")
    findings = list(candidate.findings)
    if baseline is not None:
        previous = _parse(baseline, registry, "baseline")
        findings.extend(previous.findings)
        for key in sorted(previous.keys | candidate.keys):
            if key not in previous.keys or key not in candidate.keys:
                side = "baseline" if key not in previous.keys else "candidate"
                findings.append(_issue(key, "MISSING_METRIC", "metric", f"Missing from {side}", "comparison"))
            elif key in previous.metrics and key in candidate.metrics:
                result = previous.metrics[key].compare(candidate.metrics[key], policy)
                findings.extend(_finding(key, d, "comparison") for d in result.diagnostics)
    if contract is not None:
        requirements = dict(contract.entries)
        for key in sorted(requirements.keys() | candidate.keys):
            if key not in requirements:
                if not contract.allow_extra:
                    findings.append(_issue(key, "UNEXPECTED_METRIC", "metric", "Not declared in contract", "contract"))
            elif key not in candidate.keys:
                findings.append(_issue(key, "MISSING_METRIC", "metric", "Required metric absent", "contract"))
            elif key in candidate.metrics:
                result = requirements[key].check(candidate.metrics[key])
                findings.extend(_finding(key, d, "contract") for d in result.diagnostics)
    # Stable output regardless of JSON key order. Stage distinguishes independent checks.
    ordered = tuple(sorted(set(findings), key=lambda f: (f.stage, f.key, f.code, f.field, f.message)))
    return LintReport(ordered, len(candidate.keys))


def lint(metrics: MetricCollection, *, baseline: MetricCollection | None = None,
         contract: MetricContract | None = None, policy: CompatibilityPolicy = STRICT,
         registry: MetricRegistry | None = None) -> LintReport:
    """Python entry point using the same engine as the CLI."""
    return lint_document(metrics.to_json(), baseline=None if baseline is None else baseline.to_json(),
                         contract=contract, policy=policy, registry=registry)
