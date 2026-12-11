"""Exercise the actual optional dependency, not just the adapter stub."""
from fractions import Fraction
from pathlib import Path
import re
import subprocess
import sys

import pytest

from metrictype import MetricContext, lint
from metrictype.sklearn import evaluate_binary

sklearn = pytest.importorskip("sklearn")
from sklearn import metrics  # noqa: E402
import numpy as np  # noqa: E402


def test_real_sklearn_capture():
    context = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="v1")
    y = np.array([0, 0, 1, 1])
    scores = np.array([.1, .6, .7, .9])
    baseline = evaluate_binary(y, scores, context=context)
    candidate = evaluate_binary(y, scores, context=context, threshold=.65)
    assert baseline["accuracy"].value == Fraction(3, 4)
    assert candidate["accuracy"].value == 1
    assert float(baseline["f1"].value) == metrics.f1_score(y, scores >= .5, zero_division=0)
    assert float(baseline["precision"].value) == metrics.precision_score(y, scores >= .5, zero_division=0)
    assert float(baseline["recall"].value) == metrics.recall_score(y, scores >= .5, zero_division=0)
    assert baseline["accuracy"].context.to_dict()["capture.library_version"] == sklearn.__version__
    assert lint(candidate, baseline=baseline).counts()["error"] == 4


def test_real_zero_division():
    ctx = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="v1")
    a = evaluate_binary([0, 0], [.1, .2], context=ctx, zero_division=0)
    b = evaluate_binary([0, 0], [.1, .2], context=ctx, zero_division=1)
    assert a["f1"].value == 0
    assert b["f1"].value == 1
    assert lint(b, baseline=a).counts()["error"] == 3


def test_readme_capture_output(tmp_path):
    root = Path(__file__).resolve().parents[1]
    text = (root / "README.md").read_text(encoding="utf-8")
    examples = re.findall(r"~~~python\n(.*?)\n~~~\s*\n~~~text\n(.*?)\n~~~", text, re.S)
    assert len(examples) == 2
    for code, expected in examples:
        run = subprocess.run([sys.executable, "-c", code], cwd=tmp_path,
                             capture_output=True, text=True, check=True)
        assert run.stdout.strip() == expected.strip()
    subprocess.run([sys.executable, str(root / "examples/captured_drift.py"), "--output", str(tmp_path)], check=True)
    run = subprocess.run([sys.executable, "-m", "metrictype", "lint", str(tmp_path / "candidate.json"),
                          "--baseline", str(tmp_path / "baseline.json")], capture_output=True, text=True)
    assert run.returncode == 1
    assert run.stdout.count("[CAPTURED_EVALUATION_CHANGED]") == 4



def test_real_metric_call_capture():
    from metrictype.sklearn import capture_metric
    from metrictype import MetricCollection
    ctx = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="v1")
    y = np.array([0, 0, 1, 1])
    p = np.array([0, 1, 1, 1])
    w = np.array([1., 0., 1., 1.])
    for fn in (metrics.accuracy_score, metrics.precision_score, metrics.recall_score, metrics.f1_score):
        a = capture_metric(fn, y, p, context=ctx)
        b = capture_metric(fn, y, p, context=ctx, sample_weight=w)
        assert float(a.value) == fn(y, p)
        assert float(b.value) == fn(y, p, sample_weight=w)
        assert lint(MetricCollection({"metric": b}), baseline=MetricCollection({"metric": a})).failed()
    for average in ("macro", "micro", "weighted"):
        for fn in (metrics.precision_score, metrics.recall_score, metrics.f1_score):
            m = capture_metric(fn, y, p, context=ctx, average=average, labels=[0, 1], zero_division=0)
            assert float(m.value) == fn(y, p, average=average, labels=[0, 1], zero_division=0)
    m = capture_metric(metrics.f1_score, ["no", "yes"], ["yes", "yes"], context=ctx, pos_label="yes")
    assert float(m.value) == metrics.f1_score(["no", "yes"], ["yes", "yes"], pos_label="yes")



def test_real_pipeline_and_selection():
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from metrictype import EvaluationRun, diff_evaluations
    X = np.array([[0.], [1.], [2.], [3.], [4.], [5.]])
    y = np.array([0, 0, 0, 1, 1, 1])
    ctx = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="v1")
    a = make_pipeline(StandardScaler(with_mean=True), LogisticRegression()).fit(X, y)
    b = make_pipeline(StandardScaler(with_mean=False), LogisticRegression()).fit(X, y)
    runs = [EvaluationRun.from_pipeline(p, X, y, context=ctx) for p in (a, b)]
    for p, run in zip((a, b), runs):
        score = run.record("accuracy", metrics.accuracy_score)
        assert float(score.value) == metrics.accuracy_score(y, p.predict(X))
    diff = diff_evaluations(runs[0].report(), runs[1].report())
    assert not diff.passed
    assert {c["field"] for c in diff.changes} == {"capture.preprocessing.0.with_mean"}
    selected = EvaluationRun.from_pipeline(a, X, y, context=ctx, indices=[0, 2, 4])
    score = selected.record("accuracy", metrics.accuracy_score)
    assert float(score.value) == metrics.accuracy_score(y[[0, 2, 4]], a.predict(X)[[0, 2, 4]])
    assert not diff_evaluations(runs[0].report(), selected.report()).passed
