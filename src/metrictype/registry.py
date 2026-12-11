"""Small explicit registry; callers may supply their own definitions."""
from dataclasses import replace
from .model import MetricType, Scale


class MetricRegistry:
    def __init__(self) -> None:
        self._types: dict[tuple[str, str, str, str], MetricType] = {}

    def register(self, definition: MetricType) -> None:
        key = (definition.namespace, definition.name, definition.version, definition.aggregation)
        if key in self._types:
            raise ValueError(f"Definition already registered: {key}")
        self._types[key] = definition

    def get(self, name: str, *, namespace: str = "metrictype", version: str = "1", aggregation: str) -> MetricType:
        return self._types[(namespace, name, version, aggregation)]

    def definitions(self) -> tuple[MetricType, ...]:
        return tuple(self._types[key] for key in sorted(self._types))


def standard_registry() -> MetricRegistry:
    registry = MetricRegistry()
    ml = ("dataset", "dataset_version", "split", "protocol")
    business = ("population", "time_window", "protocol")
    performance = ("environment", "protocol", "time_window")
    for name in ("accuracy", "precision", "recall", "f1_score", "auroc"):
        aggregations = ("identity",) if name == "accuracy" else ("macro", "micro", "weighted", "binary")
        for agg in aggregations:
            registry.register(MetricType(name, aggregation=agg, direction="maximize", namespace="metrictype",
                                         minimum=0, maximum=1, required_context=ml + (("positive_class",) if agg == "binary" else ())))
    for name, unit, aggs, direction in (
        ("latency", "ms", ("mean", "p50", "p95", "p99"), "minimize"),
        ("memory_usage", "B", ("mean", "max"), "minimize"),
        ("error_rate", "ratio", ("identity",), "minimize"),
    ):
        registry.register(MetricType(name, unit=unit, aggregation=aggs[0], direction=direction,
                                     namespace="metrictype", minimum=0, maximum=1 if name == "error_rate" else None,
                                     required_context=performance))
        for agg in aggs[1:]:
            registry.register(replace(registry.get(name, aggregation=aggs[0]), aggregation=agg))
    for name in ("conversion_rate", "customer_retention"):
        registry.register(MetricType(name, aggregation="identity", direction="maximize", namespace="metrictype",
                                     minimum=0, maximum=1, required_context=business))
    registry.register(MetricType("mean_squared_error", unit="custom_squared", aggregation="mean",
                                 direction="minimize", namespace="metrictype", minimum=0,
                                 required_context=ml + ("target_unit",)))
    registry.register(MetricType("revenue", unit="EUR", aggregation="sum", namespace="metrictype",
                                 required_context=business))
    registry.register(MetricType("profit_margin", aggregation="identity", namespace="metrictype",
                                 required_context=business))
    registry.register(MetricType("throughput", unit="requests/s", aggregation="mean",
                                 direction="maximize", namespace="metrictype", minimum=0,
                                 required_context=performance))
    registry.register(MetricType("count", unit="count", aggregation="count", scale=Scale.ABSOLUTE,
                                 namespace="metrictype", minimum=0, required_context=("population", "protocol")))
    return registry
