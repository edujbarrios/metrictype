# MetricType semantic specification (draft 0.1)

A definition is a tuple of namespace, name, version, unit, scale, aggregation, direction, required context keys, optional definition identifier and canonical-unit bounds. An observation contains a definition, exact rational value, context and optional sample count, timestamp, provenance, sample partition identifiers and aggregation lineage. The timestamp is descriptive metadata; temporal comparisons use explicit context.

Comparison is a relation over two observations and a policy. Definitions must agree on every semantic field except unit. Units must have the same canonical dimension; conversion is multiplicative and exact. Unknown custom units are opaque and match only themselves. Nominal/ordinal unit changes are unsupported. Aggregation "unspecified" produces UNKNOWN, not permission. If both definition identifiers are provided and differ, the result is INCOMPATIBLE; if only one is provided, UNKNOWN. Two absent identifiers do not prove formula equivalence: the declared namespace, name, version and protocol remain caller assertions.

Context is an immutable mapping from non-empty keys to non-empty strings or null. Absent means missing, null means unknown, "$not_applicable" denotes explicit non-applicability. The union of declared and required keys is examined; a required key cannot be not applicable. A policy may acknowledge known differences for listed keys only. It never suppresses definition conflicts, unknowns or not-applicable mismatches. Built-in policies allow time_window (temporal) or environment (benchmark) differences.

Precedence: INCOMPATIBLE > UNKNOWN > CONDITIONAL > CONVERTIBLE > EXACT. All diagnostics are retained. The conversion factor maps the right unit to the left unit. Ordering is -1, 0 or 1 for left relative to right; nominal labels have no ordering. Ordering is unavailable when comparison is unknown or incompatible. Conditional ordering is conditional on the policy.

## Arithmetic

Numbers are exact Fraction values; a float is interpreted using its decimal string, not its binary expansion. JSON uses integer or reduced rational strings. Bounds are expressed in canonical units (ratio, seconds, bytes or the opaque unit). Absolute counts must be non-negative integers.

Difference is candidate minus baseline expressed in the baseline unit. Relative change is (candidate - baseline)/baseline and ratio is candidate/baseline; both require a ratio or absolute scale, positive baseline and non-negative candidate. Percentage points require a declared ratio-scale proportion with canonical domain [0,1] and multiply the canonical difference by 100. Nominal and ordinal arithmetic is rejected. Scale rules are conservative sufficient conditions, not a complete theory of empirical meaningfulness. Direction-aware improvement is numerical direction only, not statistical significance.

DerivedValue keeps an operation, result unit, operand fingerprints and compatibility diagnostics instead of inventing a semantic type. Conditional arithmetic requires acknowledgement. Mean pooling requires explicit aggregation=mean, an interval or ratio scale, strict compatibility, positive sample counts and a caller attestation of disjoint observations. Repeated leaf identities (normalized to canonical units) and overlapping nested aggregation lineage are rejected. Declared sample partition identifiers are propagated and checked for overlap; when any input declares them, all must do so. Identifiers must denote disjoint sample partitions within the same namespace of measurement; the engine cannot prove that differently named partitions are disjoint. This attestation is not independently verified. Pooling nonlinear metrics is unsupported. General addition/subtraction between distinct semantic identities, FX and uncertainty are deferred.

## Collections and contracts

A collection maps non-empty, explicit application keys to observations. Comparisons align by key, never by approximate name or row order. A missing key on either side is UNKNOWN. A report passes only when every entry is EXACT or CONVERTIBLE; conditional entries fail by default. A contract maps keys to expected definitions, a subset of exact context values, and an optional sample-count requirement. Missing required information is UNKNOWN; a conflicting definition or required context is INCOMPATIBLE. Extra metrics fail unless allow_extra is true. Contracts do not require optional observed context to equal an invented reference context. Contract checks have no numeric ordering; definition bounds apply to observations, not statistical significance or business thresholds. JSON schemas for observations, collections and contracts are bundled.

## Identity and interchange

Canonical serialization is UTF-8 JSON with sorted keys, compact separators and no NaN. Hashes are SHA-256 over versioned representations; identical fingerprints do not imply empirical validity. Type fingerprints include display units, so convertible definitions can have distinct hashes. Context entries and required keys are sorted. JSON Schema validates structure only; Python validates additional semantic conditions. The schema version is 0.1 and breaking changes may occur before 1.0.

## Boundaries

Compatibility is relative to declared facts, not an absolute claim about the world. In particular UNKNOWN can occur when comparing an observation with itself, and policy-relative relations need not support arbitrary chains of reasoning. No automatic inference of datasets, populations, currency rates or statistical significance is attempted. Custom definitions must specify meaningful aggregation, domain and required context.

For registry definitions, protocol identifiers should refer to a documented measurement procedure that includes relevant settings (for example class sets, weighting, thresholding, and AUROC one-vs-rest versus one-vs-one). The engine cannot infer or compare undocumented settings. Use definition_id and explicit contextual fields to distinguish formulas or protocols whose names are otherwise identical.

## Linting

Linting is a separate quality gate over individual observations, optional reference reports and contracts. It reuses semantic diagnostics and adds explicit severity and remediation hints. Missing metadata is a warning; definition, value and structural observation violations are errors; unit conversion is informational. Compact registry-based documents declare shared context once and supply actual name, aggregation, unit and value per observation. Invalid individual observations are not silently dropped; they produce findings. Whole-document parse failures are separate input errors. The default exit policy rejects warnings and errors. No inferred methodology, automatic fixes or empirical guarantees are implied.

## Captured evaluation context

The optional scikit-learn adapter executes the thresholding operation and supported metric calls. Reserved capture.* fields record effective settings as context, while function identifiers use definition_id. Strict comparison emits CAPTURED_EVALUATION_CHANGED for known differing capture fields; missing fields use the existing UNKNOWN rules. Caller context remains an assertion. Optional ordered sample-ID and target hashes identify input representations, not empirical equivalence. See the capture guide for the supported domain and privacy caveats.

## Evaluation run identity

EvaluationRun applies an explicit row selection to all metric inputs and captures source count and ordered selected positions. Optional sample IDs strengthen identity but are caller supplied. Supported fitted Pipeline predictions record constructor configuration of preprocessing steps, not estimator parameters or fitted state. The evaluation fingerprint excludes numerical results and hashes the versioned representation of keys, types, contexts and counts. A grouped diff reuses strict lint findings and reports observed values without attributing changes to model improvement.
