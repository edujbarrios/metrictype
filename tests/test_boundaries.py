from dataclasses import replace
from fractions import Fraction
import subprocess
import sys
import pytest

from metrictype import (
    CompatibilityPolicy, Metric, MetricContext, MetricType, Scale,
    SemanticError, Status, aggregate_mean, change, standard_registry,
)


def test_invalid_metadata():
    with pytest.raises(ValueError):
        MetricType("")
    with pytest.raises(ValueError):
        MetricContext({"a": "x"}, a="y")
    with pytest.raises(ValueError):
        MetricType("a", required_context="population")
    with pytest.raises(ValueError):
        MetricType("a", minimum=2, maximum=1)
    t = MetricType("a", aggregation="mean", minimum=0)
    with pytest.raises(ValueError):
        Metric(-1, t)
    for count in (0, -1, True):
        with pytest.raises(ValueError):
            Metric(1, t, sample_count=count)
    with pytest.raises(ValueError):
        Metric(1, t, provenance="bad")
    with pytest.raises(ValueError):
        Metric(1, t, timestamp="")
    with pytest.raises(ValueError):
        Metric(1, "wrong")


def test_invalid_serialization():
    a = Metric(1, MetricType("a", aggregation="identity"))
    data = a.to_dict()
    for patch in ({"context": []}, {"value": "1.5"}, {"provenance": "x"}, {"extra": "x"},
                  {"type": {"name": "a", "minimum": "0.5"}},
                  {"type": {"name": "a", "required_context": "x"}},
                  {"type": {"name": "a", "unexpected": True}}):
        with pytest.raises(ValueError):
            Metric.from_dict({**data, **patch})
    with pytest.raises(ValueError):
        Metric.from_json("[]")


def test_invalid_policies():
    for kwargs in ({"name": ""}, {"allowed_context_differences": "x"}, {"allowed_context_differences": ("",)}):
        with pytest.raises(ValueError):
            CompatibilityPolicy(**kwargs)


def test_exact_conversion_and_comparison_symmetry():
    t = MetricType("latency", unit="ms", aggregation="mean")
    for x in (0, 1, 200, "1/3"):
        a = Metric(x, t)
        for unit in ("s", "ms", "us", "ns", "min", "h"):
            b = a.convert(unit)
            assert b.convert("ms") == a
            assert a.compare(b).ordering == b.compare(a).ordering == 0
            assert a.compare(b).conversion_factor * b.compare(a).conversion_factor == 1
    assert Metric(1, t).compare(Metric(2, t)).ordering == -1
    assert Metric(2, t).compare(Metric(1, t)).ordering == 1


def test_semantic_boundaries():
    a = Metric(1, MetricType("rank", aggregation="identity", scale=Scale.ORDINAL))
    with pytest.raises(SemanticError):
        a.convert("%")
    assert a.compare(replace(a, type=replace(a.type, unit="%"))).status is Status.INCOMPATIBLE
    p = Metric("1/2", MetricType("ratio", aggregation="identity"))
    with pytest.raises(SemanticError):
        p.percentage_point_change(p)
    with pytest.raises(SemanticError):
        change(p, p, "unknown")
    with pytest.raises(SemanticError):
        aggregate_mean([], disjoint=True)
    t = MetricType("latency", unit="ms", aggregation="mean")
    m = Metric(1, t, sample_count=10)
    with pytest.raises(SemanticError):
        aggregate_mean([m, m], disjoint=True)
    with pytest.raises(SemanticError):
        aggregate_mean([m, replace(m, type=replace(t, unit="EUR"))], disjoint=True)


def test_units_and_registry():
    storage = MetricType("memory", unit="MiB", aggregation="max")
    assert Metric(1, storage).convert("MB").value == Fraction(1048576, 1000000)
    assert standard_registry().definitions()
    assert standard_registry().get("revenue", aggregation="sum").unit == "EUR"


def test_module_cli():
    p = subprocess.run([sys.executable, "-m", "metrictype", "--version"], capture_output=True, text=True, check=True)
    assert p.stdout.strip() == "0.1.0"
