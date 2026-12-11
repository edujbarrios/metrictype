"""Immutable semantic definitions and observations."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from fractions import Fraction
from hashlib import sha256
import json
import re
from typing import TYPE_CHECKING, Any, Mapping

if TYPE_CHECKING:
    from .compatibility import CompatibilityPolicy, CompatibilityResult
    from .operations import DerivedValue

Number = int | float | str | Decimal | Fraction


def number(value: Number) -> Fraction:
    """Parse finite decimal or rational data; floats use their decimal spelling."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal, Fraction)):
        raise ValueError("Expected a finite number, not a boolean or arbitrary object")
    try:
        return Fraction(str(value))
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError("Expected a finite number") from exc


def canonical(data: Any) -> str:
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def load_json(text: str) -> dict[str, Any]:
    """Parse a JSON object without silently overwriting duplicate keys."""
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def reject_constant(value: str) -> Any:
        raise ValueError(f"Invalid JSON constant: {value}")

    data = json.loads(text, object_pairs_hook=unique, parse_constant=reject_constant)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def fingerprint(data: Any) -> str:
    return sha256(canonical(data).encode("utf-8")).hexdigest()


def _label(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


class Scale(str, Enum):
    NOMINAL = "nominal"
    ORDINAL = "ordinal"
    INTERVAL = "interval"
    RATIO = "ratio"
    ABSOLUTE = "absolute"


class Direction(str, Enum):
    MAXIMIZE = "maximize"
    MINIMIZE = "minimize"
    NONE = "none"


class ContextState(str, Enum):
    NOT_APPLICABLE = "$not_applicable"


@dataclass(frozen=True, init=False)
class MetricContext:
    """An absent key is missing; None is unknown; NOT_APPLICABLE is explicit."""

    entries: tuple[tuple[str, str | None], ...]

    def __init__(self, values: Mapping[str, str | None] | None = None, **fields: str | None) -> None:
        merged = dict(values or {})
        if merged.keys() & fields.keys():
            raise ValueError("Duplicate context fields")
        merged.update(fields)
        for key, value in merged.items():
            _label(key, "context key")
            if value is not None:
                _label(value, f"context {key}")
        object.__setattr__(self, "entries", tuple(sorted(merged.items())))

    def to_dict(self) -> dict[str, str | None]:
        return dict(self.entries)

    def fingerprint(self) -> str:
        return fingerprint({"schema_version": "0.1", "context": self.to_dict()})


@dataclass(frozen=True)
class MetricType:
    name: str
    unit: str = "ratio"
    aggregation: str = "unspecified"
    direction: Direction | str = Direction.NONE
    scale: Scale | str = Scale.RATIO
    namespace: str = "custom"
    version: str = "1"
    required_context: tuple[str, ...] = ()
    # Bounds are stated in canonical units, not presentation units.
    minimum: Number | None = None
    maximum: Number | None = None
    definition_id: str | None = None

    def __post_init__(self) -> None:
        for key in ("name", "unit", "aggregation", "namespace", "version"):
            _label(getattr(self, key), key)
        if self.definition_id is not None:
            _label(self.definition_id, "definition_id")
        object.__setattr__(self, "scale", Scale(self.scale))
        object.__setattr__(self, "direction", Direction(self.direction))
        if isinstance(self.required_context, str):
            raise ValueError("required_context must be a sequence of keys")
        for key in self.required_context:
            _label(key, "required context key")
        object.__setattr__(self, "required_context", tuple(sorted(set(self.required_context))))
        if self.minimum is not None:
            object.__setattr__(self, "minimum", number(self.minimum))
        if self.maximum is not None:
            object.__setattr__(self, "maximum", number(self.maximum))
        if self.minimum is not None and self.maximum is not None and number(self.minimum) > number(self.maximum):
            raise ValueError("minimum exceeds maximum")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name, "unit": self.unit, "aggregation": self.aggregation,
            "direction": Direction(self.direction).value, "scale": Scale(self.scale).value,
            "namespace": self.namespace, "version": self.version,
            "required_context": list(self.required_context),
            "minimum": None if self.minimum is None else str(self.minimum),
            "maximum": None if self.maximum is None else str(self.maximum),
            "definition_id": self.definition_id,
        }

    def fingerprint(self) -> str:
        return fingerprint({"schema_version": "0.1", "type": self.to_dict()})


def parse_metric_type(data: Mapping[str, Any]) -> MetricType:
    for bound in ("minimum", "maximum"):
        value = data.get(bound)
        if value is not None and (not isinstance(value, str) or not re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:/[1-9][0-9]*)?", value)):
            raise ValueError(f"Serialized {bound} must be an integer or rational string")
    if "required_context" in data and not isinstance(data["required_context"], list):
        raise ValueError("required_context must be an array")
    try:
        return MetricType(**data)
    except TypeError as exc:
        raise ValueError("Invalid metric type fields") from exc


# Exact linear conversion factors to canonical units.
_UNITS: dict[str, tuple[str, Fraction]] = {
    "ratio": ("ratio", Fraction(1)),
    "%": ("ratio", Fraction(1, 100)),
    "percent": ("ratio", Fraction(1, 100)),
    "s": ("duration", Fraction(1)),
    "ms": ("duration", Fraction(1, 1000)),
    "us": ("duration", Fraction(1, 1000000)),
    "ns": ("duration", Fraction(1, 1000000000)),
    "min": ("duration", Fraction(60)),
    "h": ("duration", Fraction(3600)),
    "B": ("storage", Fraction(1)),
    "kB": ("storage", Fraction(1000)),
    "MB": ("storage", Fraction(1000000)),
    "KiB": ("storage", Fraction(1024)),
    "MiB": ("storage", Fraction(1048576)),
    "count": ("count", Fraction(1)),
}


def unit_info(unit: str) -> tuple[str, Fraction]:
    # Currency and custom units are opaque; no implicit FX or dimensional inference.
    return _UNITS.get(unit, (f"opaque:{unit}", Fraction(1)))


def factor(source: str, target: str) -> Fraction:
    a, x = unit_info(source)
    b, y = unit_info(target)
    if a != b:
        raise ValueError(f"Incompatible units: {source} and {target}")
    return x / y


@dataclass(frozen=True)
class Metric:
    value: Number
    type: MetricType
    context: MetricContext = field(default_factory=MetricContext)
    sample_count: int | None = None
    provenance: tuple[str, ...] = ()
    timestamp: str | None = None
    sample_partitions: tuple[str, ...] = ()
    lineage: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.type, MetricType) or not isinstance(self.context, MetricContext):
            raise ValueError("type and context must be MetricType and MetricContext")
        v = number(self.value)
        object.__setattr__(self, "value", v)
        canonical_value = v * unit_info(self.type.unit)[1]
        if self.type.minimum is not None and canonical_value < number(self.type.minimum):
            raise ValueError("Value below the metric domain")
        if self.type.maximum is not None and canonical_value > number(self.type.maximum):
            raise ValueError("Value above the metric domain")
        if self.type.scale is Scale.ABSOLUTE and (canonical_value < 0 or canonical_value.denominator != 1):
            raise ValueError("Absolute counts must be non-negative integers")
        if self.sample_count is not None and (type(self.sample_count) is not int or self.sample_count <= 0):
            raise ValueError("sample_count must be a positive integer")
        if isinstance(self.provenance, str):
            raise ValueError("provenance must be a sequence of references")
        for ref in self.provenance:
            _label(ref, "provenance reference")
        object.__setattr__(self, "provenance", tuple(self.provenance))
        if self.timestamp is not None:
            _label(self.timestamp, "timestamp")
        for key in ("sample_partitions", "lineage"):
            values = getattr(self, key)
            if isinstance(values, str):
                raise ValueError(f"{key} must be a sequence of identifiers")
            for value in values:
                _label(value, key)
            if len(set(values)) != len(values):
                raise ValueError(f"Duplicate identifiers in {key}")
            object.__setattr__(self, key, tuple(sorted(values)))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "0.1", "type": self.type.to_dict(),
            "context": self.context.to_dict(), "value": str(self.value),
            "sample_count": self.sample_count, "provenance": list(self.provenance),
            "timestamp": self.timestamp,
            "sample_partitions": list(self.sample_partitions), "lineage": list(self.lineage),
        }

    def to_json(self) -> str:
        return canonical(self.to_dict())

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Metric:
        payload = dict(data)
        if payload.pop("schema_version", None) != "0.1":
            raise ValueError("Unsupported metric schema version")
        if not isinstance(payload.get("type"), dict) or not isinstance(payload.get("context"), dict):
            raise ValueError("type and context objects are required")
        if not isinstance(payload.get("value"), str) or not re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:/[1-9][0-9]*)?", payload["value"]):
            raise ValueError("Serialized value must be an integer or rational string")
        for key in ("provenance", "sample_partitions", "lineage"):
            if key in payload and not isinstance(payload[key], list):
                raise ValueError(f"{key} must be an array")
        try:
            payload["type"] = parse_metric_type(payload["type"])
            payload["context"] = MetricContext(payload["context"])
            return cls(**payload)
        except TypeError as exc:
            raise ValueError("Invalid metric fields") from exc

    @classmethod
    def from_json(cls, text: str) -> Metric:
        return cls.from_dict(load_json(text))

    def fingerprint(self) -> str:
        return fingerprint(self.to_dict())

    def compare(self, other: Metric, policy: CompatibilityPolicy | None = None) -> CompatibilityResult:
        from .compatibility import compare
        return compare(self, other, policy)

    def convert(self, unit: str) -> Metric:
        from .operations import convert
        return convert(self, unit)

    def difference(self, other: Metric, policy: CompatibilityPolicy | None = None) -> DerivedValue:
        from .operations import change
        return change(self, other, "difference", policy)

    def relative_change(self, other: Metric, policy: CompatibilityPolicy | None = None) -> DerivedValue:
        from .operations import change
        return change(self, other, "relative_change", policy)

    def percentage_point_change(self, other: Metric, policy: CompatibilityPolicy | None = None) -> DerivedValue:
        from .operations import change
        return change(self, other, "percentage_points", policy)
