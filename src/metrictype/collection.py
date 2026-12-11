"""Named collections and reusable contracts for result-level semantic checks."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

from .compatibility import CompatibilityPolicy, CompatibilityResult, Diagnostic, Status, _definition_checks
from .model import ContextState, Metric, MetricContext, MetricType, _label, canonical, load_json


@dataclass(frozen=True)
class ReportEntry:
    key: str
    result: CompatibilityResult

    def to_dict(self) -> dict[str, Any]:
        return {"key": self.key, **self.result.to_dict()}


@dataclass(frozen=True)
class CollectionReport:
    entries: tuple[ReportEntry, ...]

    @property
    def compatible(self) -> bool:
        return bool(self.entries) and all(e.result.compatible for e in self.entries)

    def counts(self) -> dict[str, int]:
        return {s.value: sum(e.result.status is s for e in self.entries) for s in Status}

    def summary(self) -> str:
        lines = [f"{e.key}: {e.result.status.value}" for e in self.entries]
        return "\n".join(lines + ["PASS" if self.compatible else "FAIL"])

    def explain(self) -> str:
        return "\n".join(
            [f"{e.key}: {e.result.explain()}" for e in self.entries]
            + ["PASS" if self.compatible else "FAIL"]
        )

    def to_dict(self) -> dict[str, Any]:
        return {"compatible": self.compatible, "counts": self.counts(),
                "entries": [e.to_dict() for e in self.entries]}

    def to_json(self) -> str:
        return canonical(self.to_dict())


def _missing(key: str, message: str, *, extra: bool = False, policy: str = "collection") -> ReportEntry:
    code = "UNEXPECTED_METRIC" if extra else "MISSING_METRIC"
    return ReportEntry(key, CompatibilityResult(
        Status.INCOMPATIBLE if extra else Status.UNKNOWN,
        (Diagnostic(code, key, message),), policy,
    ))


@dataclass(frozen=True, init=False)
class MetricCollection:
    """Immutable mapping of explicit, application-defined keys to observations."""
    entries: tuple[tuple[str, Metric], ...]

    def __init__(self, metrics: Mapping[str, Metric]) -> None:
        if not metrics:
            raise ValueError("A metric collection cannot be empty")
        for key, metric in metrics.items():
            _label(key, "metric key")
            if not isinstance(metric, Metric):
                raise ValueError(f"{key} must be a Metric")
        object.__setattr__(self, "entries", tuple(sorted(metrics.items())))

    def __getitem__(self, key: str) -> Metric:
        return dict(self.entries)[key]

    def compare(self, other: MetricCollection, policy: CompatibilityPolicy | None = None) -> CollectionReport:
        left, right = dict(self.entries), dict(other.entries)
        entries = []
        policy_name = policy.name if policy is not None else "strict"
        for key in sorted(left.keys() | right.keys()):
            if key not in left:
                entries.append(_missing(key, "Missing from baseline", policy=policy_name))
            elif key not in right:
                entries.append(_missing(key, "Missing from candidate", policy=policy_name))
            else:
                entries.append(ReportEntry(key, left[key].compare(right[key], policy)))
        return CollectionReport(tuple(entries))

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": "0.1", "metrics": {k: m.to_dict() for k, m in self.entries}}

    def to_json(self) -> str:
        return canonical(self.to_dict())

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MetricCollection:
        if set(data) != {"schema_version", "metrics"} or data["schema_version"] != "0.1" or not isinstance(data["metrics"], dict):
            raise ValueError("Expected a version 0.1 metric collection")
        if any(not isinstance(value, dict) for value in data["metrics"].values()):
            raise ValueError("Each observation must be an object")
        return cls({key: Metric.from_dict(value) for key, value in data["metrics"].items()})

    @classmethod
    def from_json(cls, text: str) -> MetricCollection:
        return cls.from_dict(load_json(text))

    @classmethod
    def from_records(cls, records: Iterable[Mapping[str, Any]], definitions: Mapping[str, MetricType],
                     *, context_columns: Mapping[str, str] | None = None,
                     key_column: str = "key", value_column: str = "value",
                     sample_count_column: str | None = None) -> MetricCollection:
        """Import records (including DataFrame.to_dict('records')) with explicit mappings."""
        metrics: dict[str, Metric] = {}
        for row in records:
            key = row[key_column]
            _label(key, "record key")
            if key in metrics:
                raise ValueError(f"Duplicate metric key: {key}")
            context = MetricContext({k: row[column] for k, column in (context_columns or {}).items()})
            metrics[key] = Metric(row[value_column], definitions[key], context,
                                  sample_count=None if sample_count_column is None else row[sample_count_column])
        return cls(metrics)


    @classmethod
    def from_dataframe(cls, frame: Any, definitions: Mapping[str, MetricType],
                       *, context_columns: Mapping[str, str] | None = None,
                       key_column: str = "key", value_column: str = "value",
                       sample_count_column: str | None = None) -> MetricCollection:
        """Import a pandas DataFrame, normalizing missing cells to explicit None.

        pandas is optional; the core does not import it. Use a nullable integer
        dtype for sample counts if a column contains missing values.
        """
        if not frame.columns.is_unique:
            raise ValueError("DataFrame column names must be unique")
        records = frame.astype(object).where(frame.notna(), None).to_dict(orient="records")
        return cls.from_records(records, definitions, context_columns=context_columns,
                                key_column=key_column, value_column=value_column,
                                sample_count_column=sample_count_column)


@dataclass(frozen=True)
class MetricRequirement:
    """Require a semantic definition and specific known context values (a subset)."""
    definition: MetricType
    context: MetricContext = field(default_factory=MetricContext)
    require_sample_count: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.definition, MetricType) or not isinstance(self.context, MetricContext):
            raise ValueError("Expected a MetricType and MetricContext")
        if type(self.require_sample_count) is not bool:
            raise ValueError("require_sample_count must be a boolean")
        if any(v is None or v == ContextState.NOT_APPLICABLE for _, v in self.context.entries):
            raise ValueError("Contract context values must be known, applicable values")
        if self.definition.aggregation == "unspecified":
            raise ValueError("Contracts must specify aggregation explicitly")

    def check(self, metric: Metric) -> CompatibilityResult:
        incompatible, unknown, converted, conversion = _definition_checks(self.definition, metric.type)
        observed = metric.context.to_dict()
        expected = self.context.to_dict()
        for key in sorted(set(self.definition.required_context) | set(expected)):
            value = observed.get(key)
            if value is None or value == ContextState.NOT_APPLICABLE:
                unknown.append(Diagnostic("REQUIRED_CONTEXT_MISSING", key, "Contract requires a known context value"))
            elif key in expected and value != expected[key]:
                incompatible.append(Diagnostic("CONTEXT_MISMATCH", key, f"Expected {expected[key]}, got {value}"))
        if self.require_sample_count and metric.sample_count is None:
            unknown.append(Diagnostic("SAMPLE_COUNT_MISSING", "sample_count", "Contract requires a sample count"))
        status = (Status.INCOMPATIBLE if incompatible else Status.UNKNOWN if unknown
                  else Status.CONVERTIBLE if converted else Status.EXACT)
        return CompatibilityResult(status, tuple(incompatible + unknown + converted), "contract", conversion)

    def to_dict(self) -> dict[str, Any]:
        return {"definition": self.definition.to_dict(), "context": self.context.to_dict(),
                "require_sample_count": self.require_sample_count}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MetricRequirement:
        if set(data) - {"definition", "context", "require_sample_count"}:
            raise ValueError("Unexpected requirement fields")
        if not isinstance(data.get("definition"), dict) or not isinstance(data.get("context", {}), dict):
            raise ValueError("Expected definition and context objects")
        try:
            # Reuse the definition parser so contract and observation JSON use the same rules.
            definition_data = data["definition"]
            from .model import parse_metric_type
            return cls(parse_metric_type(definition_data), MetricContext(data.get("context", {})),
                       data.get("require_sample_count", False))
        except TypeError as exc:
            raise ValueError("Invalid metric requirement") from exc


@dataclass(frozen=True, init=False)
class MetricContract:
    entries: tuple[tuple[str, MetricRequirement], ...]
    allow_extra: bool

    def __init__(self, requirements: Mapping[str, MetricRequirement], *, allow_extra: bool = False) -> None:
        if not requirements or type(allow_extra) is not bool:
            raise ValueError("Expected non-empty requirements and a boolean allow_extra")
        for key, requirement in requirements.items():
            _label(key, "requirement key")
            if not isinstance(requirement, MetricRequirement):
                raise ValueError(f"{key} must be a MetricRequirement")
        object.__setattr__(self, "entries", tuple(sorted(requirements.items())))
        object.__setattr__(self, "allow_extra", allow_extra)

    def check(self, metrics: MetricCollection) -> CollectionReport:
        expected, observed = dict(self.entries), dict(metrics.entries)
        entries = []
        for key in sorted(expected.keys() | observed.keys()):
            if key not in expected:
                if not self.allow_extra:
                    entries.append(_missing(key, "Not declared in contract", extra=True, policy="contract"))
            elif key not in observed:
                entries.append(_missing(key, "Required metric absent", policy="contract"))
            else:
                entries.append(ReportEntry(key, expected[key].check(observed[key])))
        return CollectionReport(tuple(entries))

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": "0.1", "allow_extra": self.allow_extra,
                "requirements": {k: r.to_dict() for k, r in self.entries}}

    def to_json(self) -> str:
        return canonical(self.to_dict())

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MetricContract:
        if (set(data) - {"schema_version", "allow_extra", "requirements"}
                or data.get("schema_version") != "0.1" or not isinstance(data.get("requirements"), dict)):
            raise ValueError("Expected a version 0.1 metric contract")
        if any(not isinstance(r, dict) for r in data["requirements"].values()):
            raise ValueError("Each requirement must be an object")
        return cls({k: MetricRequirement.from_dict(r) for k, r in data["requirements"].items()},
                   allow_extra=data.get("allow_extra", False))

    @classmethod
    def from_json(cls, text: str) -> MetricContract:
        return cls.from_dict(load_json(text))
