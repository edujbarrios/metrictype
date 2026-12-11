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

## Next steps

Expand only after validating the integration on existing evaluation workflows. Possible extensions: captured filtering, preprocessing provenance, probability-based multiclass metrics and evaluation configuration from fitted pipelines. Arbitrary code instrumentation, automatic dataset identity and claims of complete reproducibility are not part of this release.
