"""Policy-relative compatibility with structured, deterministic diagnostics."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
from typing import Any

from .model import ContextState, Metric, MetricType, Scale, factor, number


class Status(str, Enum):
    EXACT = "EXACT"
    CONVERTIBLE = "CONVERTIBLE"
    CONDITIONAL = "CONDITIONAL"
    INCOMPATIBLE = "INCOMPATIBLE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Diagnostic:
    code: str
    field: str
    message: str


@dataclass(frozen=True)
class CompatibilityPolicy:
    name: str = "strict"
    allowed_context_differences: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Policy name must be non-empty")
        if isinstance(self.allowed_context_differences, str):
            raise ValueError("Expected a sequence of context keys")
        if any(not isinstance(k, str) or not k.strip() for k in self.allowed_context_differences):
            raise ValueError("Expected non-empty context keys")
        object.__setattr__(self, "allowed_context_differences", tuple(sorted(set(self.allowed_context_differences))))


STRICT = CompatibilityPolicy()
TEMPORAL = CompatibilityPolicy("temporal", ("time_window",))
BENCHMARK = CompatibilityPolicy("benchmark", ("environment",))


@dataclass(frozen=True)
class CompatibilityResult:
    status: Status
    diagnostics: tuple[Diagnostic, ...]
    policy: str
    conversion_factor: Fraction | None = None
    ordering: int | None = None

    @property
    def compatible(self) -> bool:
        """Conditional outcomes require explicit acknowledgement."""
        return self.status in (Status.EXACT, Status.CONVERTIBLE)

    def explain(self) -> str:
        return "\n".join([self.status.value, *(f"[{d.code}] {d.field}: {d.message}" for d in self.diagnostics)])

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value, "policy": self.policy,
            "conversion_factor": None if self.conversion_factor is None else str(self.conversion_factor),
            "ordering": self.ordering,
            "diagnostics": [{"code": d.code, "field": d.field, "message": d.message} for d in self.diagnostics],
        }

    def to_json(self) -> str:
        from .model import canonical
        return canonical(self.to_dict())


def _definition_checks(left: MetricType, right: MetricType) -> tuple[list[Diagnostic], list[Diagnostic], list[Diagnostic], Fraction | None]:
    incompatible: list[Diagnostic] = []
    unknown: list[Diagnostic] = []
    converted: list[Diagnostic] = []
    for key in ("name", "namespace", "version", "scale", "aggregation", "direction", "required_context", "minimum", "maximum"):
        a, b = getattr(left, key), getattr(right, key)
        if a != b:
            code = "AGGREGATION_MISMATCH" if key == "aggregation" else "METRIC_DEFINITION_MISMATCH"
            incompatible.append(Diagnostic(code, key, f"{a} vs {b}"))
    if left.definition_id != right.definition_id:
        if left.definition_id is None or right.definition_id is None:
            unknown.append(Diagnostic("DEFINITION_ID_UNKNOWN", "definition_id", "One observation lacks a declared definition identifier"))
        else:
            incompatible.append(Diagnostic("DEFINITION_ID_MISMATCH", "definition_id", f"{left.definition_id} vs {right.definition_id}"))
    if left.aggregation == right.aggregation == "unspecified":
        unknown.append(Diagnostic("AGGREGATION_UNKNOWN", "aggregation", "Declare the aggregation explicitly (e.g. identity, mean, macro)."))
    conversion = None
    try:
        conversion = factor(right.unit, left.unit)
        if left.unit != right.unit:
            if left.scale in (Scale.NOMINAL, Scale.ORDINAL):
                incompatible.append(Diagnostic("UNSUPPORTED_OPERATION", "unit", "No scale conversion for nominal or ordinal codes"))
            else:
                converted.append(Diagnostic("CONVERSION_REQUIRED", "unit", f"{right.unit} to {left.unit}; factor {conversion}"))
    except ValueError as exc:
        incompatible.append(Diagnostic("UNIT_INCOMPATIBLE", "unit", str(exc)))
    return incompatible, unknown, converted, conversion


def compare(left: Metric, right: Metric, policy: CompatibilityPolicy | None = None) -> CompatibilityResult:
    policy = policy or STRICT
    if not isinstance(policy, CompatibilityPolicy):
        raise TypeError("Expected CompatibilityPolicy")
    incompatible, unknown, converted, conversion = _definition_checks(left.type, right.type)
    conditional: list[Diagnostic] = []
    a, b = left.context.to_dict(), right.context.to_dict()
    required = set(left.type.required_context) | set(right.type.required_context)
    for key in sorted(a.keys() | b.keys() | required):
        if key not in a or key not in b or a[key] is None or b[key] is None:
            unknown.append(Diagnostic("CONTEXT_MISSING_OR_UNKNOWN", key, "Both observations must declare known context"))
        elif key in required and ContextState.NOT_APPLICABLE in (a[key], b[key]):
            unknown.append(Diagnostic("REQUIRED_CONTEXT_MISSING", key, "Required context cannot be marked not applicable"))
        elif a[key] != b[key]:
            if key in policy.allowed_context_differences and ContextState.NOT_APPLICABLE not in (a[key], b[key]):
                conditional.append(Diagnostic("CONTEXT_DIFFERENCE_ACKNOWLEDGED", key, f"{a[key]} vs {b[key]} under {policy.name}"))
            else:
                code = "CAPTURED_EVALUATION_CHANGED" if key.startswith("capture.") else "CONTEXT_MISMATCH"
                incompatible.append(Diagnostic(code, key, f"{a[key]} vs {b[key]}"))
    diagnostics = tuple(incompatible + unknown + conditional + converted)
    if incompatible:
        status = Status.INCOMPATIBLE
    elif unknown:
        status = Status.UNKNOWN
    elif conditional:
        status = Status.CONDITIONAL
    elif converted:
        status = Status.CONVERTIBLE
    else:
        status = Status.EXACT
    ordering = None
    if status in (Status.EXACT, Status.CONVERTIBLE, Status.CONDITIONAL) and conversion is not None:
        x, y = number(left.value), number(right.value) * conversion
        if left.type.scale is not Scale.NOMINAL:
            ordering = (x > y) - (x < y)
    return CompatibilityResult(status, diagnostics, policy.name, conversion, ordering)
