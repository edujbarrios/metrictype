"""Group shared evaluation changes without interpreting raw score deltas."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .collection import MetricCollection
from .lint import lint
from .model import canonical, fingerprint


def evaluation_fingerprint(collection: MetricCollection) -> str:
    """Hash declared evaluation representation, excluding measured values."""
    return fingerprint({"format": "evaluation-v1", "metrics": {
        key: {"type": metric.type.to_dict(), "context": metric.context.to_dict(),
              "sample_count": metric.sample_count}
        for key, metric in collection.entries
    }})


@dataclass(frozen=True)
class EvaluationDiff:
    baseline_fingerprint: str
    candidate_fingerprint: str
    changes: tuple[dict[str, Any], ...]
    values: tuple[dict[str, Any], ...]
    passed: bool

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": "0.1", "baseline_fingerprint": self.baseline_fingerprint,
                "candidate_fingerprint": self.candidate_fingerprint, "changes": list(self.changes),
                "values": list(self.values), "passed": self.passed}

    def to_json(self) -> str:
        return canonical(self.to_dict())

    def explain(self) -> str:
        lines = ["Evaluation changes:"]
        for change in self.changes:
            keys = ", ".join(change["metrics"])
            lines.append(f"{change['severity'].upper()} [{change['code']}] {change['field']}: "
                         f"{change['message']} (metrics: {keys})")
        if not self.changes:
            lines.append("No differences detected in declared evaluation semantics.")
        lines.append("Observed values (not evidence of improvement):")
        for value in self.values:
            before = value["baseline"]
            after = value["candidate"]
            a = "missing" if before is None else f"{before['value']} {before['unit']}"
            b = "missing" if after is None else f"{after['value']} {after['unit']}"
            lines.append(f"{value['key']}: {a} -> {b} [{value['status']}]")
        lines.append("PASS" if self.passed else "REVIEW REQUIRED")
        return "\n".join(lines)


def diff_evaluations(baseline: MetricCollection, candidate: MetricCollection) -> EvaluationDiff:
    """Compare typed reports, grouping identical findings across metrics."""
    report = lint(candidate, baseline=baseline)
    grouped: dict[tuple[str, ...], list[str]] = {}
    for item in report.findings:
        key = (item.stage, item.severity.value, item.code, item.field, item.message, item.hint)
        grouped.setdefault(key, []).append(item.key)
    changes = tuple({
        "stage": key[0], "severity": key[1], "code": key[2], "field": key[3],
        "message": key[4], "hint": key[5], "metrics": sorted(set(names)),
    } for key, names in sorted(grouped.items()))
    left, right = dict(baseline.entries), dict(candidate.entries)
    statuses = {entry.key: entry.result.status.value for entry in baseline.compare(candidate).entries}
    values = tuple({
        "key": key,
        "baseline": None if key not in left else {"value": str(left[key].value), "unit": left[key].type.unit},
        "candidate": None if key not in right else {"value": str(right[key].value), "unit": right[key].type.unit},
        "status": statuses[key],
    } for key in sorted(left.keys() | right.keys()))
    return EvaluationDiff(evaluation_fingerprint(baseline), evaluation_fingerprint(candidate),
                          changes, values, not report.failed())
