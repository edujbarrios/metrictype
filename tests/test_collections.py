from dataclasses import replace
from importlib.resources import files
import json

import jsonschema
import pytest

from metrictype import (
    Metric, MetricCollection, MetricContext, MetricContract, MetricRequirement,
    MetricType, Status, SemanticError, aggregate_mean, TEMPORAL,
)
from metrictype.cli import main


def definition(**kwargs):
    return MetricType("latency", unit="ms", aggregation="mean", **kwargs)


def test_collection_alignment_and_json():
    a = Metric(100, definition())
    b = a.convert("s")
    baseline = MetricCollection({"x": a, "absent": a})
    candidate = MetricCollection({"x": b, "added": b})
    result = baseline.compare(candidate)
    assert [e.key for e in result.entries] == ["absent", "added", "x"]
    assert result.counts()["UNKNOWN"] == 2
    assert result.counts()["CONVERTIBLE"] == 1
    assert not result.compatible
    assert "FAIL" in result.summary()
    assert "MISSING_METRIC" in result.explain()
    assert json.loads(result.to_json())["compatible"] is False
    assert MetricCollection.from_json(baseline.to_json()) == baseline
    assert MetricCollection({"x": a}).compare(MetricCollection({"x": b})).compatible
    with pytest.raises(ValueError):
        MetricCollection({})
    with pytest.raises(ValueError):
        MetricCollection.from_json('{"schema_version":"0.1","metrics":{"x":{},"x":{}}}')


def test_contract_subset_and_definition_id():
    t = definition(required_context=("protocol",), definition_id="latency-v1")
    req = MetricRequirement(t, MetricContext(protocol="v1"), require_sample_count=True)
    contract = MetricContract({"api": req})
    valid = Metric(100, t, MetricContext(protocol="v1", environment="prod"), sample_count=10)
    assert req.check(valid).status is Status.EXACT
    assert req.check(valid.convert("s")).status is Status.CONVERTIBLE
    assert req.check(replace(valid, sample_count=None)).status is Status.UNKNOWN
    assert req.check(replace(valid, context=MetricContext())).status is Status.UNKNOWN
    assert req.check(replace(valid, context=MetricContext(protocol="v2"))).status is Status.INCOMPATIBLE
    assert req.check(replace(valid, type=replace(t, definition_id=None))).status is Status.UNKNOWN
    assert req.check(replace(valid, type=replace(t, definition_id="v2"))).status is Status.INCOMPATIBLE
    assert contract.check(MetricCollection({"api": valid})).compatible
    extras = MetricCollection({"api": valid, "other": valid})
    assert not contract.check(extras).compatible
    assert MetricContract({"api": req}, allow_extra=True).check(extras).compatible
    assert not contract.check(MetricCollection({"other": valid})).compatible
    assert MetricContract.from_json(contract.to_json()) == contract
    with pytest.raises(ValueError):
        MetricRequirement(t, MetricContext(protocol=None))
    with pytest.raises(ValueError):
        MetricRequirement(MetricType("unspecified"))
    with pytest.raises(ValueError):
        MetricContract({})


def test_record_import():
    t = definition(required_context=("protocol",))
    rows = [{"key": "api", "value": "1/3", "method": "v1", "n": 2}]
    c = MetricCollection.from_records(rows, {"api": t}, context_columns={"protocol": "method"}, sample_count_column="n")
    assert c["api"].sample_count == 2
    assert str(c["api"].value) == "1/3"
    assert c["api"].context.to_dict() == {"protocol": "v1"}
    with pytest.raises(ValueError):
        MetricCollection.from_records(rows * 2, {"api": t})
    with pytest.raises(KeyError):
        MetricCollection.from_records(rows, {})


def test_lineage_and_sample_partitions():
    t = definition()
    a = Metric(100, t, sample_count=2, sample_partitions=("a",))
    b = Metric(200, t, sample_count=3, sample_partitions=("b",))
    c = Metric(50, t, sample_count=5, sample_partitions=("c",))
    pooled = aggregate_mean([a, b], disjoint=True)
    assert pooled.sample_partitions == ("a", "b")
    assert len(pooled.lineage) == 2
    assert aggregate_mean([pooled, c], disjoint=True).value == 105
    assert Metric.from_json(pooled.to_json()) == pooled
    for other in (a, a.convert("s"), replace(c, sample_partitions=("a",)), replace(c, sample_partitions=())):
        with pytest.raises(SemanticError):
            aggregate_mean([pooled, other], disjoint=True)
    raw_a = replace(a, sample_partitions=())
    raw_b = replace(b, sample_partitions=())
    raw = aggregate_mean([raw_a, raw_b], disjoint=True)
    with pytest.raises(SemanticError):
        aggregate_mean([raw, raw_a.convert("s")], disjoint=True)


def test_cli_schemas_and_contracts(tmp_path, capsys):
    t = definition(required_context=("protocol",))
    a = Metric(100, t, MetricContext(protocol="v1"))
    baseline = MetricCollection({"api": a})
    bad = MetricCollection({"api": replace(a, context=MetricContext(protocol="v2"))})
    contract = MetricContract({"api": MetricRequirement(t, MetricContext(protocol="v1"))})
    for name, obj in (("metric", a), ("collection", baseline), ("contract", contract)):
        schema = json.loads(files("metrictype").joinpath(f"{name}.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(obj.to_dict(), schema)
    b, c, k = (tmp_path / name for name in ("b.json", "c.json", "contract.json"))
    for path, obj in ((b, baseline), (c, bad), (k, contract)):
        path.write_text(obj.to_json(), encoding="utf-8")
    assert main(["check", str(b), "--contract", str(k)]) == 0
    assert main(["check", str(c), "--contract", str(k), "--json"]) == 1
    assert '"compatible":false' in capsys.readouterr().out
    assert main(["compare-collections", str(b), str(c)]) == 1
    assert main(["schema", "--kind", "contract"]) == 0
    assert main(["check", str(c), "--contract", str(tmp_path / "missing")]) == 2
    assert baseline.compare(baseline, TEMPORAL).compatible


def test_invalid_collection_and_contract_inputs():
    from metrictype import CompatibilityPolicy

    t = definition()
    a = Metric(1, t)
    for payload in (
        {"schema_version": "0.2", "metrics": {"x": a.to_dict()}},
        {"schema_version": "0.1", "metrics": {"x": 1}},
        {"schema_version": "0.1", "metrics": {}, "extra": True},
    ):
        with pytest.raises(ValueError):
            MetricCollection.from_dict(payload)
    with pytest.raises(ValueError):
        MetricCollection({"x": 1})
    with pytest.raises(ValueError):
        MetricCollection({"": a})
    for payload in (
        {"schema_version": "0.2", "requirements": {}},
        {"schema_version": "0.1", "requirements": {"x": "bad"}},
    ):
        with pytest.raises(ValueError):
            MetricContract.from_dict(payload)
    for payload in (
        {"definition": t.to_dict(), "extra": True},
        {"definition": "bad"},
        {"definition": t.to_dict(), "context": []},
        {"definition": t.to_dict(), "require_sample_count": 1},
    ):
        with pytest.raises(ValueError):
            MetricRequirement.from_dict(payload)
    with pytest.raises(ValueError):
        MetricContract({"x": a})
    with pytest.raises(ValueError):
        MetricContract({"x": MetricRequirement(t)}, allow_extra=1)
    with pytest.raises(ValueError):
        Metric.from_json('{"value":NaN}')
    with pytest.raises(ValueError):
        Metric(1, t, sample_partitions=("a", "a"))
    with pytest.raises(ValueError):
        Metric(1, t, lineage="bad")
    with pytest.raises(TypeError):
        a.compare(a, "strict")
    assert a.compare(a, CompatibilityPolicy()).compatible


def test_comparison_policy_and_definition_identity():
    t = definition(definition_id="v1", required_context=("time_window",))
    a = Metric(100, t, MetricContext(time_window="jan"))
    b = Metric(200, t, MetricContext(time_window="feb"))
    report = MetricCollection({"x": a}).compare(MetricCollection({"x": b}), TEMPORAL)
    assert report.counts()["CONDITIONAL"] == 1
    assert not report.compatible
    assert a.compare(replace(a, type=replace(t, definition_id=None))).status is Status.UNKNOWN
    assert a.compare(replace(a, type=replace(t, definition_id="v2"))).status is Status.INCOMPATIBLE


def test_pooling_order_and_unit_invariance():
    from fractions import Fraction
    from itertools import permutations

    t = definition()
    metrics = [
        Metric(100, t, sample_count=2, sample_partitions=("a",)),
        Metric(200, t, sample_count=3, sample_partitions=("b",)),
        Metric(50, t, sample_count=5, sample_partitions=("c",)),
    ]
    for ordering in permutations(metrics):
        result = aggregate_mean(ordering, disjoint=True)
        assert result.value == 105
        assert result.sample_count == 10
        assert result.sample_partitions == ("a", "b", "c")
        assert result.lineage == aggregate_mean(metrics, disjoint=True).lineage
    converted = aggregate_mean([m.convert("s") for m in metrics], disjoint=True)
    assert converted.value == Fraction(105, 1000)
    assert converted.lineage == aggregate_mean(metrics, disjoint=True).lineage
