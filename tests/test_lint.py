import json
from dataclasses import replace
from pathlib import Path

import pytest

from metrictype import (
    Metric, MetricCollection, MetricContext, MetricContract, MetricRequirement,
    MetricType, Severity, TEMPORAL, lint, lint_document, standard_registry,
)
from metrictype.cli import main
from metrictype.lint import _RULES


def compact(metrics, context=None):
    return json.dumps({"format": "metrictype-results-v1", "context": context or {}, "metrics": metrics})


def row(**overrides):
    return {"name": "accuracy", "aggregation": "identity", "unit": "ratio", "value": "0.9", **overrides}


CTX = {"dataset": "demo", "dataset_version": "1", "split": "test", "protocol": "v1"}


def test_compact_clean_and_conversion():
    baseline = compact({"a": row()}, CTX)
    candidate = compact({"a": row(unit="%", value="95")}, CTX)
    assert not lint_document(baseline).failed()
    report = lint_document(candidate, baseline=baseline)
    assert report.metrics_checked == 1
    assert report.counts() == {"error": 0, "warning": 0, "info": 1}
    assert not report.failed()
    assert report.findings[0].code == "CONVERSION_REQUIRED"
    assert "::notice title=CONVERSION_REQUIRED::" in report.format_github()


def test_compact_bad_rows_continue():
    bad = row()
    del bad["unit"]
    report = lint_document(compact({
        "ok": row(), "missing": bad, "invalid": row(value="NaN"),
        "unknown": row(name="other"), "unit": row(unit="EUR"),
        "non-object": 1, "extra": row(extra=True), "context": row(context=[]),
        "unknown-context": row(context={"split": None}),
    }, CTX))
    assert report.metrics_checked == 9
    assert report.counts() == {"error": 5, "warning": 3, "info": 0}
    assert report.failed("error")
    assert {f.code for f in report.findings} == {
        "MISSING_METADATA", "INVALID_OBSERVATION", "UNKNOWN_DEFINITION", "UNIT_INCOMPATIBLE",
        "REQUIRED_CONTEXT_MISSING",
    }
    assert all(f.hint for f in report.findings)
    assert "9 metrics checked" in report.format_text()
    assert json.loads(report.to_json())["failed"]
    with pytest.raises(ValueError):
        report.failed("info")


def test_unknown_context_warning_and_github_escaping():
    r = lint_document(compact({"x\n::error::injected%": row(context={"split": None})}, CTX))
    assert r.failed() and not r.failed("error")
    assert r.findings[0].severity is Severity.WARNING
    github = r.format_github()
    assert "%0A" in github and "%25" in github
    assert "\n::error::injected" not in github


def test_baseline_and_contract():
    definition = standard_registry().get("accuracy", aggregation="identity")
    contract = MetricContract({"a": MetricRequirement(definition, MetricContext(split="test"), True),
                               "required": MetricRequirement(definition)})
    baseline = compact({"a": row(), "gone": row()}, CTX)
    candidate = compact({"a": row(context={"split": "validation"}), "extra": row()}, CTX)
    r = lint_document(candidate, baseline=baseline, contract=contract)
    assert r.failed()
    assert {"CONTEXT_MISMATCH", "SAMPLE_COUNT_MISSING", "MISSING_METRIC", "UNEXPECTED_METRIC"} <= {f.code for f in r.findings}
    assert {f.stage for f in r.findings} == {"comparison", "contract"}
    allowed = MetricContract({"a": MetricRequirement(definition)}, allow_extra=True)
    assert not lint_document(candidate, contract=allowed).failed()
    invalid = compact({"a": row(value="oops")}, CTX)
    assert not any(f.code == "MISSING_METRIC" and f.key == "a"
                   for f in lint_document(invalid, baseline=baseline, contract=contract).findings)


def test_typed_and_registry_audit():
    t = standard_registry().get("accuracy", aggregation="identity")
    a = Metric("0.8", t, MetricContext(CTX))
    c = MetricCollection({"a": a})
    assert not lint(c).failed()
    fake = replace(a, type=replace(t, minimum=None, maximum=None, required_context=()))
    r = lint(MetricCollection({"a": fake}))
    assert any(f.code == "METRIC_DEFINITION_MISMATCH" for f in r.findings)
    custom = MetricCollection({"x": Metric(1, MetricType("x"))})
    assert {f.code for f in lint(custom).findings} == {"AGGREGATION_UNKNOWN", "CONTEXT_UNDECLARED"}
    unregistered = MetricCollection({"x": Metric(1, MetricType("x", namespace="metrictype"))})
    assert "UNKNOWN_DEFINITION" in {f.code for f in lint(unregistered).findings}
    malformed = c.to_dict()
    malformed["metrics"]["bad"] = {"oops": 1}
    assert lint_document(json.dumps(malformed)).counts()["error"] == 1
    registry = standard_registry()
    registry.register(MetricType("custom", namespace="team", aggregation="mean", unit="ms",
                                 required_context=("protocol",)))
    assert not lint_document(compact({"x": row(name="custom", namespace="team", aggregation="mean", unit="ms")}, CTX),
                             registry=registry).failed()


def test_policy_and_rule_catalog():
    t = MetricType("revenue", unit="EUR", aggregation="sum", required_context=("time_window",))
    a = MetricCollection({"x": Metric(10, t, MetricContext(time_window="jan"))})
    b = MetricCollection({"x": Metric(20, t, MetricContext(time_window="feb"))})
    r = lint(b, baseline=a, policy=TEMPORAL)
    assert r.counts()["warning"] == 1
    assert all(severity in Severity and hint for severity, hint in _RULES.values())


@pytest.mark.parametrize("text", [
    "{}", '{"schema_version":"0.1","metrics":{}}',
    '{"format":"metrictype-results-v1","extra":1,"metrics":{}}',
    '{"format":"metrictype-results-v1","context":[],"metrics":{"x":{}}}',
    '{"format":"metrictype-results-v1","metrics":{"":{}}}',
    '{"format":"metrictype-results-v1","metrics":{"x":{},"x":{}}}',
])
def test_bad_documents(text):
    with pytest.raises(ValueError):
        lint_document(text)


def test_cli_lint(tmp_path, capsys):
    candidate = tmp_path / "candidate.json"
    baseline = tmp_path / "baseline.json"
    candidate.write_text(compact({"a": row(context={"split": None})}, CTX))
    baseline.write_text(compact({"a": row()}, CTX))
    assert main(["lint", str(candidate)]) == 1
    assert "REQUIRED_CONTEXT_MISSING" in capsys.readouterr().out
    assert main(["lint", str(candidate), "--fail-on", "error", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["failed"] is False
    assert main(["lint", str(candidate), "--baseline", str(baseline), "--format", "github"]) == 1
    assert "::warning" in capsys.readouterr().out
    t = standard_registry().get("accuracy", aggregation="identity")
    contract = tmp_path / "contract.json"
    contract.write_text(MetricContract({"a": MetricRequirement(t)}).to_json())
    assert main(["lint", str(baseline), "--contract", str(contract)]) == 0
    assert main(["lint", str(tmp_path / "missing.json")]) == 2


def test_shipped_demo():
    root = Path(__file__).resolve().parents[1] / "examples/lint"
    r = lint_document((root / "candidate.json").read_text(), baseline=(root / "baseline.json").read_text())
    assert r.counts() == {"error": 1, "warning": 0, "info": 0}
    assert r.findings[0].code == "AGGREGATION_MISMATCH"


def test_formula_ids_are_optional_but_compared():
    a = compact({"a": row(definition_id="v1")}, CTX)
    b = compact({"a": row(definition_id="v2")}, CTX)
    assert not lint_document(a).failed()
    r = lint_document(b, baseline=a)
    assert [f.code for f in r.findings] == ["DEFINITION_ID_MISMATCH"]
