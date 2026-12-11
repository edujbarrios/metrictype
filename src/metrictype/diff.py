"""Group shared evaluation changes without interpreting raw score deltas."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
import re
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


def _display_value(value: dict[str, Any] | None) -> str:
    if value is None:
        return "missing"
    rational = Fraction(value["value"])
    with localcontext() as ctx:
        ctx.prec = 8
        rounded = Decimal(rational.numerator) / Decimal(rational.denominator)
    prefix = "" if Fraction(rounded) == rational else "~"
    return f"{prefix}{rounded} {value['unit']} (n={value['sample_count'] if value['sample_count'] is not None else '?'})"


def _display_change(change: dict[str, Any]) -> str:
    message = change["message"]
    if change["field"].endswith("_sha256"):
        pair = re.fullmatch(r"([0-9a-f]{64}) vs ([0-9a-f]{64})", message)
        if pair:
            a, b = pair.groups()
            short_a, short_b = a[:12] + "..." + a[-6:], b[:12] + "..." + b[-6:]
            if short_a != short_b:
                return f"{short_a} vs {short_b}"
    return message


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
                         f"{_display_change(change)} (metrics: {keys})")
        if not self.changes:
            lines.append("No differences detected in declared evaluation semantics.")
        lines.append("Observed values (rounded for display; not evidence of improvement):")
        for value in self.values:
            before = value["baseline"]
            after = value["candidate"]
            a = _display_value(before)
            b = _display_value(after)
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
        "baseline": None if key not in left else {"value": str(left[key].value), "unit": left[key].type.unit, "sample_count": left[key].sample_count},
        "candidate": None if key not in right else {"value": str(right[key].value), "unit": right[key].type.unit, "sample_count": right[key].sample_count},
        "status": statuses[key],
    } for key in sorted(left.keys() | right.keys()))
    return EvaluationDiff(evaluation_fingerprint(baseline), evaluation_fingerprint(candidate),
                          changes, values, not report.failed())
