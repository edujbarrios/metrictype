"""Unit tests for metric-call capture without requiring sklearn."""
from types import SimpleNamespace
import pytest

from metrictype import MetricContext, Status
from metrictype import sklearn as adapter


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


def test_weights_and_effective_defaults(backend):
    capture = adapter.capture_metric
    a = capture(backend.accuracy_score, Y, P, context=CTX)
    b = capture(backend.accuracy_score, Y, P, context=CTX, normalize=True)
    assert a == b
    c = capture(backend.accuracy_score, Y, P, context=CTX, sample_weight=[1, 0, 1, 1])
    d = capture(backend.accuracy_score, Y, P, context=CTX, sample_weight=[1, 1, 1, 1])
    assert float(a.value) == .75 and c.value == 1
    assert a.compare(c).status is Status.INCOMPATIBLE
    assert {d.field for d in c.compare(d).diagnostics} == {"capture.sample_weight_sha256"}
    assert c.context.to_dict()["capture.sample_weight"] == "explicit"
    assert capture(backend.accuracy_score, Y, Y, context=CTX).compare(a).compatible


def test_label_configuration(backend):
    capture = adapter.capture_metric
    a = capture(backend.f1_score, Y, P, context=CTX)
    assert a.context.to_dict()["capture.zero_division"] == "warn"
    assert a.context.to_dict()["positive_class"] == "1"
    b = capture(backend.f1_score, Y, P, context=CTX, zero_division=0)
    assert a.compare(b).diagnostics[0].field == "capture.zero_division"
    c = capture(backend.f1_score, Y, P, context=CTX, average="macro")
    d = capture(backend.f1_score, Y, P, context=CTX, average="macro", labels=[0])
    assert c.context.to_dict()["capture.labels"] == "[0,1]"
    assert d.context.to_dict()["capture.labels"] == "[0]"
    assert c.compare(d).status is Status.INCOMPATIBLE
    s = capture(backend.f1_score, ["no", "yes"], ["yes", "yes"], context=CTX, pos_label="yes")
    assert s.context.to_dict()["capture.positive_label"] == '"yes"'


def test_optional_digests(backend):
    a = adapter.capture_metric(backend.accuracy_score, Y, P, context=CTX,
                               sample_ids=["a", "b", "c", "d"], fingerprint_targets=True)
    b = adapter.capture_metric(backend.accuracy_score, [0, 1, 1, 1], P, context=CTX,
                               sample_ids=["a", "x", "c", "d"], fingerprint_targets=True)
    assert {d.field for d in a.compare(b).diagnostics} == {"capture.targets_sha256", "capture.sample_ids_sha256"}
    assert "capture.targets_sha256" not in adapter.capture_metric(backend.accuracy_score, Y, P, context=CTX).context.to_dict()


@pytest.mark.parametrize("kwargs", [
    {"normalize": False}, {"sample_weight": [1]}, {"sample_weight": [0]*4},
    {"sample_weight": [1, -1, 1, 1]}, {"sample_weight": [1, float("nan"), 1, 1]},
    {"sample_weight": [1, "1", 1, 1]}, {"sample_weight": [1e308]*4},
    {"sample_ids": ["a"]}, {"sample_ids": ["a", "a", "b", "c"]},
    {"fingerprint_targets": 1}, {"context": {}},
    {"context": MetricContext({"capture.adapter": "fake"})},
])
def test_bad_options(backend, kwargs):
    with pytest.raises(ValueError):
        adapter.capture_metric(backend.accuracy_score, Y, P, **{"context": CTX, **kwargs})


@pytest.mark.parametrize("targets,predictions", [([], []), ([0], []), ([.1], [1]), ([0], ["1"]), ("01", "01")])
def test_bad_labels(backend, targets, predictions):
    with pytest.raises(ValueError):
        adapter.capture_metric(backend.accuracy_score, targets, predictions, context=CTX)


@pytest.mark.parametrize("kwargs", [
    {"average": None}, {"average": "samples"}, {"zero_division": float("nan")},
    {"pos_label": "1"}, {"labels": [0]}, {"average": "macro", "labels": [0, 0]},
    {"average": "macro", "labels": []}, {"average": "macro", "labels": ["0"]},
])
def test_bad_f1_options(backend, kwargs):
    with pytest.raises(ValueError):
        adapter.capture_metric(backend.f1_score, Y, P, context=CTX, **kwargs)


def test_callable_and_signature(backend):
    with pytest.raises(ValueError):
        adapter.capture_metric(lambda a, b: 1, Y, P, context=CTX)
    with pytest.raises(TypeError):
        adapter.capture_metric(backend.accuracy_score, Y, P, context=CTX, nonsense=True)
    def unexpected(y_true, y_pred):
        return 1
    backend.accuracy_score = unexpected
    with pytest.raises(ValueError, match="signature"):
        adapter.capture_metric(unexpected, Y, P, context=CTX)
