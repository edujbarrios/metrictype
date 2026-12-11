# Lint numerical results

The linter is a deterministic quality gate for numerical result artifacts. Run it immediately after an evaluation or data pipeline, before publishing a dashboard or accepting a comparison.

## Input formats

Use a typed collection (MetricCollection.to_json()) for full custom definitions, or the compact metrictype-results-v1 JSON format for common registry metrics. A compact document has format, optional shared context, and a non-empty metrics object keyed by stable application identifiers. Each observation requires name, aggregation, unit and value. Optional fields: namespace, version, context, sample_count and definition_id. Local context overrides shared context, including explicit null. Numeric strings preserve decimal input exactly; JSON numbers are accepted using Python's numeric parsing. The registry supplies constraints, not evidence that the actual producer used the declared methodology. Custom definitions can be passed via the Python registry argument or represented as full typed collections. Bare numeric mappings are not accepted as typed evidence.

See the baseline and candidate JSON files in examples/lint. The candidate intentionally changes macro F1 to weighted F1.

## Commands

~~~bash
metrictype lint examples/lint/candidate.json --baseline examples/lint/baseline.json
metrictype lint results.json --contract contract.json --format json
metrictype lint results.json --baseline baseline.json --format github
~~~

Exit codes: 0 no findings at or above the selected failure threshold, 1 lint failure, 2 malformed document or IO failure. An invalid individual observation produces a finding and does not stop checking other observations. A malformed document envelope or duplicate JSON key is rejected. Baseline and contract are optional and can be combined; all checks are retained. The metric count refers to candidate keys, including invalid observations. Each finding identifies stage, key, field, severity, code, message and hint.

Default failure threshold is warning. Use --fail-on error only when intentionally accepting warnings; info never fails. Comparison policies do not make contextual differences disappear: acknowledged differences remain warnings. GitHub format emits escaped workflow annotations, JSON format is machine-readable, and the default text output includes remediation hints.

## Rules

| Severity | Examples |
| --- | --- |
| Error | AGGREGATION_MISMATCH, METRIC_DEFINITION_MISMATCH, DEFINITION_ID_MISMATCH, UNIT_INCOMPATIBLE, CONTEXT_MISMATCH, MISSING_METRIC, UNEXPECTED_METRIC, INVALID_OBSERVATION |
| Warning | MISSING_METADATA, UNKNOWN_DEFINITION, AGGREGATION_UNKNOWN, DEFINITION_ID_UNKNOWN, REQUIRED_CONTEXT_MISSING, CONTEXT_MISSING_OR_UNKNOWN, CONTEXT_DIFFERENCE_ACKNOWLEDGED, CONTEXT_UNDECLARED, SAMPLE_COUNT_MISSING |
| Info | CONVERSION_REQUIRED |

UNSUPPORTED_OPERATION is also an error. Conversion notices concern compatibility of units; they do not automatically rewrite files. Missing metric keys fail even when other observations pass. Custom metrics without any declared context produce a warning; explicit context and required fields should reflect the measurement process.

## CI example

After the producer writes results.json, keep baseline.json and contract.json under version control. Install MetricType from the local checkout (or an explicitly pinned package once published):

~~~yaml
- run: python -m pip install -e .
- run: metrictype lint results.json --baseline baseline.json --contract contract.json --format github
~~~

A baseline change is a deliberate review decision. Do not copy candidate metadata from the baseline merely to make linting pass.

## Python API

Call lint(collection, baseline=previous, contract=contract) for MetricCollection instances, or lint_document(text, baseline=previous_text, contract=contract) for JSON text. Both return LintReport. Use findings, counts(), failed(), format_text(), to_json(), or format_github(). Pass a custom MetricRegistry when compact definitions need application-specific types. The linter reads declared metadata and checks it against its registry, baseline or contract. It does not run the producing code or infer undocumented context.

Captured evaluation fields use CAPTURED_EVALUATION_CHANGED for known mismatches. See [capture evaluation settings](capture.md) for automatic capture using the optional scikit-learn adapter.
