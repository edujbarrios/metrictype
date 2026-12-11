# Capturing evaluation semantics

MetricType's first automatic adapter is opt-in. Replace a binary probability evaluation step with evaluate_binary, which applies the threshold to the actual input scores, invokes scikit-learn metrics and attaches effective settings to each observation.

Install from source with pip install -e ".[sklearn]". The core remains dependency-free.

## Supported workflow

The adapter accepts one-dimensional binary labels (0 or 1) and finite class-1 probabilities in [0, 1] of equal non-zero length. It uses score >= threshold to form predictions. The default threshold is 0.5. Accuracy is normalized; precision, recall and F1 use binary averaging, positive label 1, and explicit zero_division of 0 or 1 (default 0). This probability adapter does not support sample weights, filtering, multiclass or multilabel evaluation. For weighted or multiclass label-based calls, use capture_metric below. Input preprocessing is not performed or traced.

The resulting MetricCollection contains accuracy, precision, recall and f1. Each contains the function identifier and captured context fields. The scikit-learn version is recorded conservatively: a version difference calls for review, not proof of changed mathematical behavior. A change to a captured field is an incompatible comparison under the strict policy. User-defined comparison policies can explicitly acknowledge a field difference; this is not automatic proof of comparability.

## Capture and compare

~~~python
from pathlib import Path
from metrictype import MetricContext, lint
from metrictype.sklearn import evaluate_binary

ctx = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="binary-v1")
y = [0, 0, 1, 1]
scores = [.1, .6, .7, .9]
before = evaluate_binary(y, scores, context=ctx)
after = evaluate_binary(y, scores, context=ctx, threshold=.65)
Path("baseline.json").write_text(before.to_json(), encoding="utf-8")
Path("candidate.json").write_text(after.to_json(), encoding="utf-8")
print(lint(after, baseline=before).format_text())
~~~

The linter emits one CAPTURED_EVALUATION_CHANGED finding for the threshold on each of the four metrics. It does not report semantic drift merely because scores or resulting metric values change.

~~~bash
metrictype lint candidate.json --baseline baseline.json --format json
~~~

The default exit status is 1 on semantic drift. An absent capture field on one side yields unknown context rather than a claim of equivalence.

## Data identity and privacy

The caller must supply meaningful dataset, dataset_version, split and protocol context. These are not inferred. The adapter reserves capture.* and positive_class so a caller cannot override captured fields through context.

Optionally pass unique sample_ids in input order and/or fingerprint_targets=True. The adapter hashes the ordered string IDs and binary target sequence separately using SHA-256 over versioned JSON. Raw IDs, targets and predictions are not written into the collection. Hashes are opt-in, not anonymization: low-entropy inputs may be guessed, and artifacts still contain context, sample counts and numeric results. Do not publish sensitive artifacts. Different hashes indicate a different ordered input sequence; equal hashes do not establish dataset equivalence, correct alignment, or identical features. Upstream transformations, sample selection and score calibration are outside the capture boundary.

## Capture individual metric calls

Use capture_metric with the actual supported sklearn callable: accuracy_score, precision_score, recall_score or f1_score. It binds the installed function signature and applies defaults before evaluating, so omitted and explicitly equivalent defaults produce the same captured context. It rejects unsupported functions and signatures rather than pretending to trace them.

Inputs must be non-empty equal-length one-dimensional integer or string labels of a common type. Accuracy must be normalized. Precision, recall and F1 support binary, macro, micro and weighted scalar averages. Binary averaging requires a matching positive label and no explicit labels list; other averages capture the explicit label list or the inferred union of labels in targets and predictions. Changes to inferred labels can require review even when only predictions change. Explicit and inferred label selection are distinguished conservatively. zero_division supports 'warn', 0 and 1; non-finite outputs are not supported.

Weights are passed to sklearn as finite non-negative floats of matching length and positive finite sum. The exact ordered float representation passed is hashed with a versioned encoding. The digest changes when weights change, even if a common scaling leaves a metric unchanged; this is a review signal rather than proof of a mathematical difference. Passing weights opts into recording their digest. Raw weight vectors are not serialized, but hashes are not anonymization. Without weights, the captured mode is 'none'. A missing digest on one side is unknown; a known mode difference is incompatible.

The individual-call and probability adapters have distinct capture identities and cannot establish equivalence across capture modes. The individual-call adapter does not know how predicted labels were produced, so it cannot infer a threshold or preprocessing settings.

~~~bash
python examples/weight_drift.py
~~~

## Evaluation runs and preprocessing

EvaluationRun takes aligned source targets and predictions, optional row indices, sample IDs and weights, and applies the selection once before recording metrics. Indices must be unique, in range and non-empty. Its selected-position digest describes positions in the supplied source arrays, not global sample identity; provide stable sample IDs for stronger evidence. The run captures source count and actual selected positions, and applies the same selection to labels, predictions, IDs and weights. Multiple record calls share this snapshot. Export run.report() as a MetricCollection.

EvaluationRun.from_pipeline executes predict on a fitted sklearn Pipeline over the complete feature input, then selects the rows for scoring. It records preprocessing configuration before and after predict and rejects configuration mutation. Supported exact transformer classes are StandardScaler, MinMaxScaler, RobustScaler, Binarizer and SimpleImputer, plus passthrough. Unsupported steps or non-canonical parameters raise an error. Configuration includes step names, order, class and constructor parameters, not fitted statistics, feature content, final estimator settings, or arbitrary preprocessing outside the pipeline. Constructor configuration changes trigger review even if the change is harmless. Avoid storing sensitive configuration or sample digests in public artifacts.

~~~python
from sklearn.metrics import accuracy_score
from metrictype import EvaluationRun, MetricContext, diff_evaluations

ctx = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="v1")
a = EvaluationRun([0, 0, 1, 1], [0, 1, 1, 1], context=ctx)
b = EvaluationRun([0, 0, 1, 1], [0, 1, 1, 1], context=ctx, indices=[0, 2, 3])
for run in (a, b):
    run.record("accuracy", accuracy_score)
print(diff_evaluations(a.report(), b.report()).explain())
~~~

Use evaluation_fingerprint(report) for a deterministic hash of metric keys, definitions, context and sample counts, excluding observed values. This identifies the recorded representation, not complete equivalence. diff_evaluations groups lint findings by stage, code, field and message, listing all affected metrics. Observed values and sample counts are reported separately without interpreting incompatible differences as improvement. Text output rounds non-terminating or long values to eight significant decimal digits (marked with ~ when inexact) and abbreviates changed SHA-256 digests when distinguishable. JSON retains exact rational values and full digests. CLI: metrictype diff baseline.json candidate.json [--json]. Exit codes: 0 passes default lint policy, 1 requires review, 2 invalid input.

The runnable examples/selection_drift.py uses a fitted real classifier and a feature-based evaluation cohort change. No data downloads are needed.

## Next steps

Expand only after validating the integration on existing evaluation workflows. Possible extensions: wider pipeline support, optional fitted-state fingerprints, probability-based multiclass metrics and easier framework integration. Arbitrary code instrumentation, automatic dataset identity and claims of complete reproducibility are not part of this release.
