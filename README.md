# MetricType

**Detect when your metrics change meaning, not just value.**

A model's accuracy improves from 75% to 100%. Same model scores, same targets, same metric name. Was the model improved, or did an evaluation setting change?

MetricType captures supported evaluation settings at calculation time and checks for semantic drift between runs. Its first automatic adapter covers binary probability classification with scikit-learn.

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

## What it captures today

- Effective classification threshold and comparison operator.
- scikit-learn version, metric function and positive class.
- Undefined-metric handling, normalization and sample count.
- Optional order-sensitive digests of sample IDs and targets.

Changed predictions alone are not considered semantic drift. Changes in captured evaluation settings require review before reporting improvements.

## Use it as a CI quality gate

Save captured collections using to_json() and compare artifacts from different runs:

~~~bash
python examples/captured_drift.py --output reports
metrictype lint reports/candidate.json --baseline reports/baseline.json --format github
~~~

The same linter accepts manually typed numerical results from other tools. It reports incompatible units, aggregation, missing context and contract violations, with actionable diagnostics and JSON output.

## Scope

MetricType does not automatically trace arbitrary Python code. Dataset identity, split and external preprocessing remain caller declarations; the current adapter cannot discover hidden upstream changes. It supports binary 0/1 targets, class-1 probabilities, and unweighted accuracy, precision, recall and F1. No predictions or raw targets are stored; optional hashes may still be sensitive.

- [Capture guide and limitations](https://github.com/edujbarrios/metrictype/blob/main/docs/capture.md)
- [Lint rules and CI](https://github.com/edujbarrios/metrictype/blob/main/docs/lint.md)
- [Python examples and outputs](https://github.com/edujbarrios/metrictype/blob/main/docs/examples.md)
- [Collections, contracts and pandas](https://github.com/edujbarrios/metrictype/blob/main/docs/collections.md)
- [Semantic specification](https://github.com/edujbarrios/metrictype/blob/main/docs/specification.md)

Version 0.1.0 is under development; not published to PyPI.

Apache-2.0 · [Eduardo J. Barrios](https://www.edujbarrios.com/) · [@edujbarrios](https://github.com/edujbarrios)
