"""A change in evaluation weights, not a change in predictions."""
from metrictype import MetricContext
from metrictype.sklearn import capture_metric
from sklearn.metrics import accuracy_score

context = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="v1")
targets = [0, 0, 1, 1]
predictions = [0, 1, 1, 1]
before = capture_metric(accuracy_score, targets, predictions, context=context)
after = capture_metric(accuracy_score, targets, predictions, context=context,
                       sample_weight=[1, 0, 1, 1])
print(f"Accuracy: {float(before.value):.2f} -> {float(after.value):.2f}")
for diagnostic in before.compare(after).diagnostics:
    print(f"{diagnostic.code}: {diagnostic.field}")
