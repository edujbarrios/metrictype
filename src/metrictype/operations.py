"""Conservative operations; derived results never inherit an operand type."""
from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Any, Iterable

from .compatibility import CompatibilityPolicy, CompatibilityResult, Status, compare
from .model import Direction, Metric, Scale, factor, fingerprint, number, unit_info


class SemanticError(ValueError):
    def __init__(self, message: str, result: CompatibilityResult | None = None) -> None:
        super().__init__(message)
        self.result = result


@dataclass(frozen=True)
class DerivedValue:
    value: Fraction
    unit: str
    operation: str
    operands: tuple[str, ...]
    compatibility: CompatibilityResult
    improvement: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": str(self.value), "unit": self.unit, "operation": self.operation,
            "operands": list(self.operands), "compatibility": self.compatibility.to_dict(),
            "improvement": self.improvement,
        }


def convert(metric: Metric, unit: str) -> Metric:
    if metric.type.scale in (Scale.NOMINAL, Scale.ORDINAL) and metric.type.unit != unit:
        raise SemanticError("Unit conversion is unsupported for nominal or ordinal scales")
    return replace(metric, value=number(metric.value) * factor(metric.type.unit, unit), type=replace(metric.type, unit=unit))


def change(baseline: Metric, candidate: Metric, operation: str, policy: CompatibilityPolicy | None = None,
           *, acknowledge: bool = False) -> DerivedValue:
    """Calculate candidate minus baseline, or an explicitly requested transformation."""
    result = compare(baseline, candidate, policy)
    if not result.compatible and not (result.status is Status.CONDITIONAL and acknowledge):
        raise SemanticError(result.explain(), result)
    scale = baseline.type.scale
    if scale in (Scale.NOMINAL, Scale.ORDINAL):
        raise SemanticError("Arithmetic on nominal or ordinal codes is unsupported", result)
    x = number(baseline.value)
    y = number(candidate.value) * factor(candidate.type.unit, baseline.type.unit)
    delta = y - x
    unit = baseline.type.unit
    if operation == "difference":
        value = delta
    elif operation in ("relative_change", "ratio"):
        if scale not in (Scale.RATIO, Scale.ABSOLUTE) or x <= 0 or y < 0:
            raise SemanticError("Requires a ratio/absolute scale, positive baseline and non-negative candidate", result)
        value = (delta if operation == "relative_change" else y) / x
        unit = "ratio"
    elif operation == "percentage_points":
        if (unit_info(unit)[0] != "ratio" or scale is not Scale.RATIO
                or baseline.type.minimum != 0 or baseline.type.maximum != 1):
            raise SemanticError("Percentage points require a declared ratio-scale proportion with bounds [0, 1]", result)
        a, b = x * unit_info(unit)[1], y * unit_info(unit)[1]
        if not (0 <= a <= 1 and 0 <= b <= 1):
            raise SemanticError("Percentage points require proportions in [0, 1]", result)
        value = (b - a) * 100
        unit = "percentage_points"
    else:
        raise SemanticError(f"Unsupported operation: {operation}", result)
    direction = baseline.type.direction
    improvement = None if direction is Direction.NONE else (delta > 0 if direction is Direction.MAXIMIZE else delta < 0)
    return DerivedValue(value, unit, operation, (baseline.fingerprint(), candidate.fingerprint()), result, improvement)


def aggregate_mean(metrics: Iterable[Metric], *, disjoint: bool = False) -> Metric:
    """Pool arithmetic means only under an explicit disjoint-sample assumption."""
    items = tuple(metrics)
    if not items:
        raise SemanticError("At least one metric is required")
    base = items[0]
    if not disjoint:
        raise SemanticError("Explicitly attest disjoint samples before pooling")
    if base.type.aggregation != "mean" or base.type.scale not in (Scale.INTERVAL, Scale.RATIO):
        raise SemanticError("Only arithmetic means on interval/ratio scales are supported")
    total = Fraction(0)
    count = 0
    seen: set[str] = set()
    partitions: set[str] = set()
    partitioned = any(item.sample_partitions for item in items)
    for item in items:
        # A leaf identity is independent of supported presentation-unit conversion.
        payload = item.to_dict()
        dimension, multiplier = unit_info(item.type.unit)
        payload["type"]["unit"] = dimension
        payload["value"] = str(number(item.value) * multiplier)
        leaves = set(item.lineage) or {fingerprint(payload)}
        if leaves & seen:
            raise SemanticError("Duplicate observation or overlapping aggregation lineage")
        seen.update(leaves)
        if partitioned and not item.sample_partitions:
            raise SemanticError("All inputs must declare sample partitions when any input does")
        if partitions.intersection(item.sample_partitions):
            raise SemanticError("Overlapping declared sample partitions")
        partitions.update(item.sample_partitions)
        result = compare(base, item)
        if not result.compatible:
            raise SemanticError(result.explain(), result)
        if item.sample_count is None:
            raise SemanticError("Every mean requires its sample count")
        total += number(item.value) * factor(item.type.unit, base.type.unit) * item.sample_count
        count += item.sample_count
    return Metric(total / count, base.type, base.context, count,
                  tuple(item.fingerprint() for item in items) + ("assumption:disjoint_samples",),
                  sample_partitions=tuple(sorted(partitions)), lineage=tuple(sorted(seen)))
