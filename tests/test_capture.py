"""Core capture tests with a stub; real sklearn integration runs separately."""
from fractions import Fraction
from types import SimpleNamespace
import pytest

from metrictype import MetricCollection, MetricContext, Status, lint
from metrictype import sklearn as adapter


CTX = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="v1")
Y = [0, 0, 1, 1]
S = [.1, .6, .7, .9]


@pytest.fixture
def stub(monkeypatch):
    calls = []

    def accuracy_score(y, pred, **kwargs):
        calls.append(("accuracy", y, pred, kwargs))
        return sum(a == b for a, b in zip(y, pred)) / len(y)

    def precision_score(y, pred, **kwargs):
        calls.append(("precision", y, pred, kwargs))
        return 0.5

    def recall_score(y, pred, **kwargs):
        calls.append(("recall", y, pred, kwargs))
        return 0.5

    def f1_score(y, pred, **kwargs):
        calls.append(("f1", y, pred, kwargs))
        return 0.5

    metrics = SimpleNamespace(accuracy_score=accuracy_score, precision_score=precision_score,
                              recall_score=recall_score, f1_score=f1_score)
    monkeypatch.setattr(adapter, "_backend", lambda: ("test-version", metrics))
    return calls


def test_captured_settings_and_drift(stub):
    baseline = adapter.evaluate_binary(Y, S, context=CTX)
    candidate = adapter.evaluate_binary(Y, S, context=CTX, threshold=.65)
    assert baseline["accuracy"].value == Fraction(3, 4)
    assert candidate["accuracy"].value == 1
    assert stub[0] == ("accuracy", Y, [0, 1, 1, 1], {"normalize": True})
    assert stub[1][3] == {"average": "binary", "pos_label": 1, "zero_division": 0}
    assert stub[4][2] == [0, 0, 1, 1]
    result = baseline["accuracy"].compare(candidate["accuracy"])
    assert result.status is Status.INCOMPATIBLE
    assert [(d.code, d.field) for d in result.diagnostics] == [
        ("CAPTURED_EVALUATION_CHANGED", "capture.threshold")]
    report = lint(candidate, baseline=baseline)
    assert report.counts() == {"error": 4, "warning": 0, "info": 0}
    assert not lint(baseline).failed()
    assert MetricCollection.from_json(candidate.to_json()) == candidate


def test_predictions_change_without_semantic_drift(stub):
    a = adapter.evaluate_binary(Y, S, context=CTX)
    b = adapter.evaluate_binary(Y, [.1, .2, .7, .9], context=CTX)
    assert a["accuracy"].value != b["accuracy"].value
    assert not lint(b, baseline=a).failed()
    assert a.compare(b).compatible


def test_undefined_metrics_and_dataset_digests(stub):
    a = adapter.evaluate_binary(Y, S, context=CTX, sample_ids=["a", "b", "c", "d"], fingerprint_targets=True)
    b = adapter.evaluate_binary([0, 1, 1, 1], S, context=CTX,
                                sample_ids=["a", "x", "c", "d"], fingerprint_targets=True, zero_division=1)
    fields = {d.field for d in a["f1"].compare(b["f1"]).diagnostics}
    assert fields == {"capture.sample_ids_sha256", "capture.targets_sha256", "capture.zero_division"}
    assert "capture.zero_division" not in a["accuracy"].context.to_dict()
    assert "capture.targets_sha256" not in adapter.evaluate_binary(Y, S, context=CTX)["accuracy"].context.to_dict()
    assert "capture.sample_ids_sha256" not in adapter.evaluate_binary(Y, S, context=CTX)["accuracy"].context.to_dict()
    assert stub[5][3]["zero_division"] == 1


@pytest.mark.parametrize("kwargs", [
    {"threshold": -1}, {"threshold": float("nan")}, {"threshold": True}, {"threshold": "0.5"},
    {"zero_division": True}, {"zero_division": 2}, {"fingerprint_targets": 1},
    {"sample_ids": ["a"]}, {"sample_ids": ["a", "b", "a", "c"]},
    {"sample_ids": ["", "b", "c", "d"]},
    {"context": {}}, {"context": MetricContext({"capture.threshold": "0.9"})},
    {"context": MetricContext(positive_class="0")},
])
def test_bad_options(kwargs):
    with pytest.raises(ValueError):
        adapter.evaluate_binary(Y, S, **{"context": CTX, **kwargs})


@pytest.mark.parametrize("y,s", [
    ([], []), ([0], []), ([2], [.1]), ([[0]], [.1]), ([0], [float("inf")]),
    ([0], [1.01]), ([0], ["0.2"]),
])
def test_bad_inputs(y, s):
    with pytest.raises(ValueError):
        adapter.evaluate_binary(y, s, context=CTX)


def test_missing_backend(monkeypatch):
    import builtins
    original = builtins.__import__

    def blocked(name, *args, **kwargs):
        if name == "sklearn":
            raise ImportError("missing")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocked)
    with pytest.raises(ImportError, match="metrictype"):
        adapter._backend()


def test_threshold_boundary(stub):
    report = adapter.evaluate_binary([1], [.5], context=CTX, threshold=.5)
    assert report["accuracy"].value == 1
    assert stub[0][2] == [1]
