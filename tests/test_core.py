from dataclasses import FrozenInstanceError, replace
from fractions import Fraction
import json
import pytest

from metrictype import (
    BENCHMARK, TEMPORAL, ContextState, Metric, MetricContext, MetricType, Scale,
    SemanticError, Status, aggregate_mean, change, standard_registry,
)


def metric(value=1, **kwargs):
    return Metric(value, MetricType("latency", unit="ms", aggregation="mean", **kwargs))


def test_identity_and_conversion():
    a = metric(250)
    b = a.convert("s")
    assert b.value == Fraction(1, 4)
    assert a.compare(b).status is Status.CONVERTIBLE
    assert a.compare(b).ordering == 0
    assert a.type.fingerprint() != b.type.fingerprint()
    assert a.convert("ms") == a
    assert b.convert("ms") == a


def test_context_policy_and_precedence():
    t = MetricType("revenue", unit="EUR", aggregation="sum", required_context=("population", "time_window"))
    a = Metric(100, t, MetricContext(population="A", time_window="Jan"))
    b = Metric(120, t, MetricContext(population="A", time_window="Feb"))
    assert a.compare(b).status is Status.INCOMPATIBLE
    assert a.compare(b, TEMPORAL).status is Status.CONDITIONAL
    with pytest.raises(SemanticError):
        a.relative_change(b, TEMPORAL)
    assert change(a, b, "relative_change", TEMPORAL, acknowledge=True).value == Fraction(1, 5)
    unknown = Metric(120, t, MetricContext(population=None, time_window="Feb"))
    assert a.compare(unknown, TEMPORAL).status is Status.UNKNOWN
    bad = replace(unknown, type=replace(t, unit="USD"))
    assert a.compare(bad, TEMPORAL).status is Status.INCOMPATIBLE
    assert not a.compare(unknown, TEMPORAL).compatible


@pytest.mark.parametrize("value", [None, ContextState.NOT_APPLICABLE])
def test_required_unknown(value):
    t = MetricType("count", aggregation="count", required_context=("population",))
    a = Metric(1, t, MetricContext(population=value))
    assert a.compare(a).status is Status.UNKNOWN


def test_optional_not_applicable():
    a = replace(metric(), context=MetricContext(environment=ContextState.NOT_APPLICABLE))
    b = replace(metric(), context=MetricContext(environment="cpu"))
    assert a.compare(a).status is Status.EXACT
    assert a.compare(b, BENCHMARK).status is Status.INCOMPATIBLE


def test_aggregation_and_definition_mismatch():
    a = metric()
    b = replace(a, type=replace(a.type, aggregation="p95"))
    assert a.compare(b).status is Status.INCOMPATIBLE
    assert "AGGREGATION_MISMATCH" in a.compare(b).explain()
    unspecified = Metric(1, MetricType("custom"))
    assert unspecified.compare(unspecified).status is Status.UNKNOWN


def test_changes():
    t = MetricType("accuracy", aggregation="identity", minimum=0, maximum=1, direction="maximize")
    a, b = Metric(.8, t), Metric(.9, t)
    assert a.percentage_point_change(b).value == 10
    assert a.relative_change(b).value == Fraction(1, 8)
    assert a.difference(b).improvement is True
    assert change(a, b, "ratio").value == Fraction(9, 8)
    assert b.difference(a).improvement is False
    assert a.percentage_point_change(b.convert("%")).value == 10
    with pytest.raises(SemanticError):
        Metric(0, t).relative_change(b)


@pytest.mark.parametrize("scale", [Scale.NOMINAL, Scale.ORDINAL])
def test_non_arithmetic_scale(scale):
    t = MetricType("rank", aggregation="identity", scale=scale)
    a, b = Metric(1, t), Metric(2, t)
    with pytest.raises(SemanticError):
        a.difference(b)
    if scale is Scale.NOMINAL:
        assert a.compare(b).ordering is None
    else:
        assert a.compare(b).ordering == -1


@pytest.mark.parametrize("value", [True, float("nan"), float("inf"), "1/0", "bad"])
def test_invalid_numbers(value):
    with pytest.raises(ValueError):
        metric(value)


def test_bounds_and_count():
    t = MetricType("accuracy", unit="%", aggregation="identity", minimum=0, maximum=1)
    assert Metric(99, t).convert("ratio").value == Fraction(99, 100)
    with pytest.raises(ValueError):
        Metric(101, t)
    with pytest.raises(ValueError):
        Metric("1/2", MetricType("count", scale=Scale.ABSOLUTE))


def test_pooling():
    a = replace(metric(100), sample_count=2)
    b = replace(metric(200), sample_count=3).convert("s")
    pooled = aggregate_mean([a, b], disjoint=True)
    assert pooled.value == 160
    assert pooled.sample_count == 5
    with pytest.raises(SemanticError):
        aggregate_mean([a, b])
    with pytest.raises(SemanticError):
        aggregate_mean([a, metric(200)], disjoint=True)
    with pytest.raises(SemanticError):
        aggregate_mean([replace(a, type=replace(a.type, aggregation="p95"))], disjoint=True)


def test_serialization_and_immutability():
    a = Metric("1/3", MetricType("rate", aggregation="identity"), MetricContext(z="b", a=None), 3, ("source",))
    assert Metric.from_json(a.to_json()) == a
    assert Metric.from_dict(a.to_dict()).fingerprint() == a.fingerprint()
    assert MetricContext(a=None, z="b").fingerprint() == a.context.fingerprint()
    with pytest.raises(FrozenInstanceError):
        a.value = 2
    with pytest.raises(ValueError):
        Metric.from_json('{"schema_version":"0.1","schema_version":"0.1"}')
    with pytest.raises(ValueError):
        Metric.from_dict({**a.to_dict(), "schema_version": "99"})


def test_registry():
    r = standard_registry()
    t = r.get("f1_score", aggregation="macro")
    assert t.required_context
    assert Metric(.5, t).compare(Metric(.6, t)).status is Status.UNKNOWN
    with pytest.raises(ValueError):
        r.register(t)
    assert r.get("latency", aggregation="p99").aggregation == "p99"
