# MetricType

**Detect when your metrics change meaning, not just value.**

A model's accuracy improves from 75% to 100%. Same model scores, same targets, same metric name. Was the model improved, or did an evaluation setting change?

MetricType captures supported evaluation settings at calculation time and checks for semantic drift between runs. Its opt-in scikit-learn adapter captures individual metric calls and binary probability evaluations, including changes to effective sample weights, selected evaluation rows and supported preprocessing configuration.

## Quickstart

Python 3.10+. Apache-2.0. The core has no runtime dependencies; scikit-learn is optional.

~~~bash
git clone https://github.com/edujbarrios/metrictype.git
cd metrictype
pip install -e ".[sklearn]"
python examples/captured_drift.py
~~~

~~~python
from metrictype import MetricContext
from metrictype.sklearn import evaluate_binary

context = MetricContext(
    dataset="demo", dataset_version="1", split="test", protocol="binary-v1"
)
targets = [0, 0, 1, 1]
scores = [0.1, 0.6, 0.7, 0.9]

before = evaluate_binary(targets, scores, context=context)
after = evaluate_binary(targets, scores, context=context, threshold=0.65)

print(f"Accuracy: {float(before['accuracy'].value):.2f} -> {float(after['accuracy'].value):.2f}")
print(before["accuracy"].compare(after["accuracy"]).explain())
~~~

~~~text
Accuracy: 0.75 -> 1.00
INCOMPATIBLE
[CAPTURED_EVALUATION_CHANGED] capture.threshold: 0.5 vs 0.65
~~~

The adapter applies the threshold itself and calls scikit-learn. The threshold is captured from the operation, not separately entered as comparison metadata. Here the apparent improvement is entirely explained by the threshold change, because the input scores and targets are identical.

## Capture existing metric calls

Keep using scikit-learn functions; replace a call with a small wrapper:

~~~python
from sklearn.metrics import accuracy_score
from metrictype.sklearn import capture_metric

from metrictype import MetricContext

context = MetricContext(dataset="demo", dataset_version="1",
                        split="test", protocol="binary-v1")
before = capture_metric(accuracy_score, [0, 0, 1, 1], [0, 1, 1, 1],
                        context=context)
after = capture_metric(accuracy_score, [0, 0, 1, 1], [0, 1, 1, 1],
                       context=context, sample_weight=[1, 0, 1, 1])

print(float(before.value), float(after.value))
print(before.compare(after).status.value)
~~~

~~~text
0.75 1.0
INCOMPATIBLE
~~~

A zero weight excludes the incorrectly classified sample from the score. MetricType captures the actual weights passed to sklearn, rather than asking you to maintain a separate description.

## Audit a complete evaluation

Record multiple metrics over the same selected rows with EvaluationRun. The run can also execute a fitted sklearn pipeline and capture the configuration of supported preprocessing steps.

~~~bash
python examples/selection_drift.py --output reports
metrictype diff reports/baseline.json reports/candidate.json
~~~

This demo trains a real model on sklearn's bundled breast-cancer dataset and compares two evaluation cohorts without changing the model. The diff groups shared changes across metrics and keeps score changes separate from semantic compatibility. Text output includes sample counts, rounded values and shortened hashes; JSON preserves exact values and full hashes.

## What it captures today

- Effective classification threshold and comparison operator.
- scikit-learn version, metric function and positive class.
- Effective default arguments, averaging, class selection, undefined-metric handling and sample count.
- Ordered sample-weight digests for individual weighted metric calls.
- Optional order-sensitive digests of sample IDs and targets.
- Actual selected row positions and supported pipeline preprocessing configuration.

Changed scores alone are not considered semantic drift in binary probability evaluations; for inferred multiclass label sets, changed class membership can trigger review. Changes in captured evaluation settings require review before reporting improvements.

## Use it as a CI quality gate

Save captured collections using to_json() and compare artifacts from different runs:

~~~bash
python examples/captured_drift.py --output reports
metrictype lint reports/candidate.json --baseline reports/baseline.json --format github
~~~

The same linter accepts manually typed numerical results from other tools. It reports incompatible units, aggregation, missing context and contract violations, with actionable diagnostics and JSON output.

## Scope

MetricType does not automatically trace arbitrary Python code. Dataset identity and split remain caller declarations. EvaluationRun captures selection it applies and configuration of supported preprocessing steps it executes through Pipeline.predict; fitted state, arbitrary transforms and upstream changes are not inferred. The probability adapter supports unweighted binary 0/1 classification. Individual calls support normalized accuracy, precision, recall and F1 on integer/string labels with scalar averaging and optional weights. No raw predictions, targets or weights are stored; hashes may still be sensitive.

- [Capture guide and limitations](https://github.com/edujbarrios/metrictype/blob/main/docs/capture.md)
- [Lint rules and CI](https://github.com/edujbarrios/metrictype/blob/main/docs/lint.md)
- [Python examples and outputs](https://github.com/edujbarrios/metrictype/blob/main/docs/examples.md)
- [Collections, contracts and pandas](https://github.com/edujbarrios/metrictype/blob/main/docs/collections.md)
- [Semantic specification](https://github.com/edujbarrios/metrictype/blob/main/docs/specification.md)

Version 0.1.0 is under development; not published to PyPI.

Apache-2.0 · [Eduardo J. Barrios](https://www.edujbarrios.com/) · [@edujbarrios](https://github.com/edujbarrios)
