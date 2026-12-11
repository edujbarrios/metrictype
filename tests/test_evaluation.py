from types import SimpleNamespace
import json

import pytest

from metrictype import EvaluationRun, MetricContext, diff_evaluations, evaluation_fingerprint
from metrictype.cli import main
from metrictype import evaluation, sklearn as adapter


CTX = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="v1")
Y = [0, 0, 1, 1]
P = [0, 1, 1, 1]


@pytest.fixture
def backend(monkeypatch):
    def accuracy_score(y_true, y_pred, *, normalize=True, sample_weight=None):
        weights = sample_weight if sample_weight is not None else [1] * len(y_true)
        return sum(w for a, b, w in zip(y_true, y_pred, weights) if a == b) / sum(weights)

    def f1_score(y_true, y_pred, *, labels=None, pos_label=1, average="binary",
                 sample_weight=None, zero_division="warn"):
        return 0.5

    metrics = SimpleNamespace(accuracy_score=accuracy_score, f1_score=f1_score,
                              precision_score=lambda: None, recall_score=lambda: None)
    monkeypatch.setattr(adapter, "_backend", lambda: ("test-version", metrics))
    return metrics


def test_selection_and_grouped_diff(backend, tmp_path, capsys):
    before = EvaluationRun(Y, P, context=CTX)
    after = EvaluationRun(Y, P, context=CTX, indices=[0, 2, 3])
    for run in (before, after):
        run.record("accuracy", backend.accuracy_score)
        run.record("f1", backend.f1_score)
    a, b = before.report(), after.report()
    assert a["accuracy"].value == 0.75
    assert b["accuracy"].value == 1
    diff = diff_evaluations(a, b)
    assert not diff.passed
    assert len(diff.changes) == 2
    assert all(c["metrics"] == ["accuracy", "f1"] for c in diff.changes)
    assert "capture.selection.positions_sha256" in diff.explain()
    assert "REVIEW REQUIRED" in diff.explain()
    assert diff.baseline_fingerprint != diff.candidate_fingerprint
    assert json.loads(diff.to_json())["passed"] is False
    p, q = tmp_path / "a.json", tmp_path / "b.json"
    p.write_text(a.to_json())
    q.write_text(b.to_json())
    assert main(["diff", str(p), str(q), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["passed"] is False
    assert main(["diff", str(p), str(p)]) == 0
    assert "PASS" in capsys.readouterr().out
    assert main(["diff", str(p), str(tmp_path / "missing")]) == 2


def test_same_procedure_changed_predictions(backend):
    a = EvaluationRun(Y, P, context=CTX)
    b = EvaluationRun(Y, Y, context=CTX, indices=range(4))
    a.record("accuracy", backend.accuracy_score)
    b.record("accuracy", backend.accuracy_score)
    diff = diff_evaluations(a.report(), b.report())
    assert diff.passed and not diff.changes
    assert evaluation_fingerprint(a.report()) == evaluation_fingerprint(b.report())
    assert a.report()["accuracy"].value != b.report()["accuracy"].value
    assert "No differences detected" in diff.explain()


def test_selection_alignment_and_duplicates(backend):
    a = EvaluationRun(Y, P, context=CTX, indices=[3, 1], sample_ids=["a", "b", "c", "d"],
                      sample_weight=[1, 2, 3, 4], fingerprint_targets=True)
    assert a.record("accuracy", backend.accuracy_score).value == adapter.capture_metric(
        backend.accuracy_score, [1, 0], [1, 1], context=CTX, sample_weight=[4, 2],
    ).value
    ctx = a.report()["accuracy"].context.to_dict()
    assert "capture.sample_ids_sha256" in ctx and "capture.targets_sha256" in ctx
    with pytest.raises(ValueError):
        a.record("accuracy", backend.accuracy_score)
    with pytest.raises(ValueError):
        a.record("other", backend.accuracy_score, sample_weight=[1, 1])
    with pytest.raises(ValueError):
        a.record("", backend.accuracy_score)
    b = EvaluationRun(Y, P, context=CTX)
    with pytest.raises(ValueError):
        b.report()
    b.record("other", backend.accuracy_score)
    assert "missing" in diff_evaluations(a.report(), b.report()).explain()


@pytest.mark.parametrize("kwargs", [
    {"indices": []}, {"indices": [0, 0]}, {"indices": [-1]}, {"indices": [4]},
    {"indices": [True]}, {"indices": [1.5]}, {"sample_ids": ["a"]},
    {"sample_ids": ["a", "b", "a", "d"]}, {"sample_ids": ["a", "", "c", "d"]},
    {"sample_weight": [0, 1, 1, 1], "indices": [0]},
    {"fingerprint_targets": 1}, {"context": {}}, {"context": MetricContext({"capture.fake": "yes"})},
])
def test_bad_selection(kwargs):
    with pytest.raises(ValueError):
        EvaluationRun(Y, P, **{"context": CTX, **kwargs})


def test_mismatched_lengths():
    with pytest.raises(ValueError):
        EvaluationRun(Y, [], context=CTX)


def test_config_values():
    assert evaluation._config_value([None, True, "x", 1, 0.5]) == [None, True, "x", 1, 0.5]
    assert evaluation._config_value(float("nan")) == {"float": "nan"}
    assert evaluation._config_value(float("inf")) == {"float": "inf"}
    assert evaluation._config_value(float("-inf")) == {"float": "-inf"}
    with pytest.raises(ValueError):
        evaluation._config_value(object())


def test_pipeline_config_and_prediction(monkeypatch, backend):
    class StandardScaler:
        def get_params(self, deep=False):
            return {"with_mean": True}
    class Pipeline:
        def __init__(self, steps):
            self.steps = steps
        def predict(self, X):
            return P
    pre = SimpleNamespace(StandardScaler=StandardScaler, MinMaxScaler=type("MinMaxScaler", (), {}),
                          RobustScaler=type("RobustScaler", (), {}), Binarizer=type("Binarizer", (), {}))
    modules = {"sklearn.pipeline": SimpleNamespace(Pipeline=Pipeline), "sklearn.preprocessing": pre,
               "sklearn.impute": SimpleNamespace(SimpleImputer=type("SimpleImputer", (), {}))}
    monkeypatch.setattr(evaluation, "import_module", modules.__getitem__)
    pipe = Pipeline([("scale", StandardScaler()), ("skip", "passthrough"), ("model", object())])
    run = EvaluationRun.from_pipeline(pipe, None, Y, context=CTX)
    assert run.record("accuracy", backend.accuracy_score).context.to_dict()["capture.preprocessing.0.with_mean"] == "true"
    assert evaluation._pipeline_config(pipe)["capture.preprocessing.1.class"] == "passthrough"
    with pytest.raises(ValueError):
        evaluation._pipeline_config(object())
    with pytest.raises(ValueError):
        evaluation._pipeline_config(Pipeline([("bad", object()), ("model", object())]))
    with pytest.raises(ValueError):
        evaluation._pipeline_config(Pipeline([]))
    def changed(X):
        pipe.steps[0] = ("changed", StandardScaler())
        return P
    pipe.predict = changed
    with pytest.raises(ValueError, match="changed during predict"):
        EvaluationRun.from_pipeline(pipe, None, Y, context=CTX)



def test_diff_human_values_and_exact_json():
    from metrictype import Metric, MetricCollection, MetricType
    from metrictype.diff import _display_change
    t = MetricType("custom", aggregation="mean")
    a = MetricCollection({"x": Metric("1/3", t, CTX, sample_count=3)})
    b = MetricCollection({"x": Metric(1, t, CTX)})
    report = diff_evaluations(a, b)
    assert "~0.33333333 ratio (n=3) -> 1 ratio (n=?)" in report.explain()
    assert report.to_dict()["values"][0]["baseline"]["value"] == "1/3"
    left = "a" * 64
    right = "a" * 30 + "b" + "a" * 33
    message = f"{left} vs {right}"
    assert _display_change({"field": "capture.test_sha256", "message": message}) == message
    assert _display_change({"field": "capture.test_sha256", "message": "unknown"}) == "unknown"
