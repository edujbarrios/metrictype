# MetricType

**Numbers have values. Metrics should have types.**

MetricType is a lightweight, open-source Python library for checking whether numerical measurements can meaningfully be compared or combined **before** doing the arithmetic.

Think of it as a semantic type system for metrics: a number carries its definition, unit, aggregation method and measurement context alongside its value.

## Why MetricType?

Suppose a dashboard reports that a model improved from 92% F1 to 96% F1. The numbers look comparable, but the first may be macro F1 on a test set and the second weighted F1 on a validation set. Subtracting them is mathematically possible; interpreting the difference as an improvement is not justified by those facts.

The same problem appears in many industries:

| Situation | What can go wrong | What MetricType checks |
| --- | --- | --- |
| Machine learning | Comparing macro F1 with weighted F1 | Definition, aggregation and evaluation context |
| Software performance | Comparing mean latency with p95 latency | Aggregation and measurement protocol |
| Business analytics | Comparing conversion rates from different populations | Population and other declared context |
| Financial reporting | Treating EUR revenue as USD revenue | Currency identity and reporting context |
| Data analysis | Averaging means without sample counts | Aggregation rules and required information |

**MetricType does not calculate F1, measure latency or collect revenue.** You continue using your existing libraries, databases and tools to obtain those values. MetricType checks the semantics of the results you provide, reports mismatches and performs supported operations only when justified by its rules.

It cannot independently verify whether the supplied metadata or measurements are true.

## Installation

Python 3.10 or later. No runtime dependencies. Version 0.1.0 is under development and has not been published to PyPI.

~~~bash
git clone https://github.com/edujbarrios/metrictype.git
cd metrictype
python -m pip install -e .
metrictype --version
~~~

~~~text
0.1.0
~~~

## How it works

| Object | Responsibility | Example |
| --- | --- | --- |
| MetricType | Defines what a metric means | F1, macro average, ratio, maximize |
| MetricContext | Describes how and where it was measured | Dataset, version, split, protocol |
| Metric | Stores a value with its type and context | 0.92 macro F1 |
| CompatibilityPolicy | Specifies which context differences may be acknowledged | Compare different reporting periods |
| CompatibilityResult | Reports the outcome and the reasons | INCOMPATIBLE: aggregation mismatch |

Metric definitions and observations are immutable. Use the built-in registry for common definitions or declare your own, including any required contextual fields.

## 1. Detect misleading model comparisons

Two models report F1 scores, but their aggregation methods differ. Use built-in definitions so required evaluation context is checked.

~~~python
from metrictype import Metric, MetricContext, standard_registry

registry = standard_registry()
context = MetricContext(
    dataset="benchmark", dataset_version="1",
    split="test", protocol="v1",
)

baseline = Metric(0.92, registry.get("f1_score", aggregation="macro"), context)
candidate = Metric(0.96, registry.get("f1_score", aggregation="weighted"), context)

result = baseline.compare(candidate)
print(result.explain())
print("Comparable:", result.compatible)
~~~

~~~text
INCOMPATIBLE
[AGGREGATION_MISMATCH] aggregation: macro vs weighted
Comparable: False
~~~

MetricType refuses to calculate a semantic difference between these observations. It does not claim that either underlying score is incorrect.

## 2. Compare measurements in different units

Two services report p95 latency under the same measurement context. One reports milliseconds and the other seconds.

~~~python
from metrictype import Metric, MetricContext, standard_registry

latency = standard_registry().get("latency", aggregation="p95")
context = MetricContext(
    environment="production", protocol="http-load-test-v1",
    time_window="same-test-window",
)

baseline = Metric(250, latency, context)
candidate = Metric(200, latency, context).convert("s")

print(baseline.compare(candidate).explain())
delta = baseline.difference(candidate)
relative = baseline.relative_change(candidate)
print(f"Difference: {delta.value} {delta.unit}")
print(f"Relative change: {relative.value * 100}%")
print("Improvement:", delta.improvement)
~~~

~~~text
CONVERTIBLE
[CONVERSION_REQUIRED] unit: s to ms; factor 1000
Difference: -50 ms
Relative change: -20%
Improvement: True
~~~

The conversion is exact. The improvement flag follows the declared optimization direction; it is not a statistical significance test.

## 3. Distinguish missing information from compatibility

Matching metric names, aggregation methods and numeric values are not enough when required metadata is missing.

~~~python
from metrictype import Metric, MetricContext, standard_registry

accuracy = standard_registry().get("accuracy", aggregation="identity")
known = Metric(0.9, accuracy, MetricContext(
    dataset="benchmark", dataset_version="1", split="test", protocol="v1",
))
unknown = Metric(0.9, accuracy, MetricContext(
    dataset="benchmark", dataset_version="1", split="test",
))

print(known.compare(unknown).explain())
~~~

~~~text
UNKNOWN
[CONTEXT_MISSING_OR_UNKNOWN] protocol: Both observations must declare known context
~~~

This is an important distinction: insufficient information is not evidence that metrics are comparable.

## 4. Compare business metrics across time

Different periods are not always a mistake. An explicit temporal policy allows the comparison to be considered conditional without silently ignoring the difference.

~~~python
from metrictype import Metric, MetricContext, TEMPORAL, change, standard_registry

revenue = standard_registry().get("revenue", aggregation="sum")
jan = Metric(1000, revenue, MetricContext(
    time_window="2026-01", population="store", protocol="net-sales-v1",
))
feb = Metric(1200, revenue, MetricContext(
    time_window="2026-02", population="store", protocol="net-sales-v1",
))

print("Strict:", jan.compare(feb).status.value)
print(jan.compare(feb, TEMPORAL).explain())
growth = change(jan, feb, "relative_change", TEMPORAL, acknowledge=True)
print(f"Revenue change: {growth.value * 100}%")
~~~

~~~text
Strict: INCOMPATIBLE
CONDITIONAL
[CONTEXT_DIFFERENCE_ACKNOWLEDGED] time_window: 2026-01 vs 2026-02 under temporal
Revenue change: 20%
~~~

The caller acknowledges the contextual difference explicitly. The policy does not validate accounting methodology or whether the periods have equal duration.

## 5. Percentage points are not relative percentages

~~~python
from metrictype import Metric, MetricContext, standard_registry

rate = standard_registry().get("conversion_rate", aggregation="identity")
context = MetricContext(
    population="store-visitors", time_window="same-window", protocol="v1",
)
baseline = Metric("0.80", rate, context)
candidate = Metric("0.90", rate, context)

pp = baseline.percentage_point_change(candidate)
relative = baseline.relative_change(candidate)
print(f"Absolute change: {pp.value} percentage points")
print(f"Relative change: {float(relative.value * 100)}%")
~~~

~~~text
Absolute change: 10 percentage points
Relative change: 12.5%
~~~

MetricType stores exact rational values using Python's Fraction type. Convert to float explicitly when a display or external library requires one.

## 6. Pool arithmetic means with the right weights

Suppose one batch has two observations with a mean of 100 ms and another has three observations with a mean of 200 ms. Averaging the two means gives 150 ms, which is incorrect for the combined five observations.

~~~python
from metrictype import Metric, MetricContext, aggregate_mean, standard_registry

latency = standard_registry().get("latency", aggregation="mean")
context = MetricContext(
    environment="production", protocol="v1", time_window="same-window",
)
a = Metric(100, latency, context, sample_count=2, provenance=("batch-a",))
b = Metric(200, latency, context, sample_count=3, provenance=("batch-b",))
pooled = aggregate_mean([a, b], disjoint=True)

print(f"Pooled mean: {pooled.value} {pooled.type.unit}")
print("Observations:", pooled.sample_count)
~~~

~~~text
Pooled mean: 160 ms
Observations: 5
~~~

Pooling requires compatible definitions, counts and an explicit caller attestation that observations are disjoint. MetricType cannot independently prove disjointness. It rejects duplicate fingerprints and unsupported aggregations such as p95 and F1.

## 7. Use structured diagnostics in applications

~~~python
from metrictype import Metric, MetricType, SemanticError

mean = Metric(150, MetricType("latency", unit="ms", aggregation="mean"))
p95 = Metric(250, MetricType("latency", unit="ms", aggregation="p95"))

try:
    mean.relative_change(p95)
except SemanticError as error:
    print(error)
    assert error.result is not None
    print("Reason:", error.result.diagnostics[0].code)
~~~

~~~text
INCOMPATIBLE
[AGGREGATION_MISMATCH] aggregation: mean vs p95
Reason: AGGREGATION_MISMATCH
~~~

Applications can use result.to_dict() or result.to_json() to report diagnostics in dashboards, CI checks or other tools.

## 8. Define your own metrics

~~~python
from metrictype import Metric, MetricContext, MetricRegistry, MetricType

registry = MetricRegistry()
registry.register(MetricType(
    "cost_per_ticket", namespace="support", unit="EUR",
    aggregation="mean", direction="minimize",
    required_context=("population", "protocol"),
))
definition = registry.get("cost_per_ticket", namespace="support", aggregation="mean")
context = MetricContext(population="support-tickets", protocol="v1")
metric = Metric("3.25", definition, context)
restored = Metric.from_json(metric.to_json())

print("Exact round trip:", restored == metric)
print("Same fingerprint:", restored.fingerprint() == metric.fingerprint())
print("Stored value:", restored.value)
~~~

~~~text
Exact round trip: True
Same fingerprint: True
Stored value: 13/4
~~~

Custom units are treated as opaque identifiers unless they belong to the supported conversion table. Custom definitions must specify meaningful aggregation, domain and required context; matching declarations alone do not prove that the underlying methodology agrees.

## Compatibility states

| Status | Meaning | Arithmetic permitted by default? |
| --- | --- | --- |
| EXACT | Definitions and declared context agree; no unit conversion needed | Yes, subject to operation-specific constraints |
| CONVERTIBLE | Compatible semantics with supported linear unit conversion | Yes, subject to operation-specific constraints |
| CONDITIONAL | Policy acknowledges a known context difference | No, explicit acknowledgement required |
| INCOMPATIBLE | Conflicting definitions, context or units | No |
| UNKNOWN | Required information is missing or unknown | No |

A matching definition does not permit arbitrary arithmetic. For example, nominal and ordinal codes cannot be subtracted using the current engine; relative change requires a positive baseline on a ratio or absolute scale; percentage points require a declared proportion with canonical bounds [0, 1].

## What is supported?

- Immutable metric definitions, measurement contexts and observations.
- Policy-relative compatibility with machine-readable reason codes.
- Exact linear conversions for supported duration, storage and ratio units.
- Differences, ratios, relative change, percentage-point differences and direction-aware improvement.
- Pooling of compatible arithmetic means with sample counts.
- Built-in definitions for ML, business and performance metrics; custom registries.
- Versioned JSON interchange, JSON Schema and SHA-256 fingerprints.
- CLI, Python API and local execution without network services.

## Command-line interface

Save two observations as JSON using the Python API:

~~~python
from pathlib import Path
from metrictype import Metric, MetricType

definition = MetricType("latency", unit="ms", aggregation="p95")
Path("baseline.json").write_text(Metric(250, definition).to_json(), encoding="utf-8")
Path("candidate.json").write_text(
    Metric(200, definition).convert("s").to_json(), encoding="utf-8"
)
~~~

~~~bash
metrictype compare baseline.json candidate.json
~~~

~~~text
CONVERTIBLE
[CONVERSION_REQUIRED] unit: s to ms; factor 1000
~~~

Other commands:

~~~bash
metrictype compare baseline.json candidate.json --json
metrictype inspect baseline.json
metrictype explain baseline.json
metrictype validate baseline.json
metrictype convert baseline.json --unit s
metrictype schema
~~~

Exit codes: 0 success or unconditional compatibility, 1 conditional/unknown/incompatible comparison, 2 invalid input or operation. The validate command checks observation structure and value bounds, not whether all comparison context is known or the measurement is correct.

## Documentation and design

- [Semantic specification](docs/specification.md)
- [Prior art and scope](docs/prior-art.md)
- [Executable examples](examples/)
- [Contributing](CONTRIBUTING.md)

MetricType is a runtime semantic layer, not a static type checker, a metrics calculator or a measurement verification system. Unit libraries handle units and conversions; MetricType focuses on whether metric observations with declared definitions and contexts can be used together. It complements, rather than replaces, metric calculation and tracking tools.

## Limitations and roadmap

Version 0.1.0 is an alpha. Compatibility depends on declared metadata. The registry is deliberately small; no implicit currency conversion, nonlinear pooling, uncertainty propagation or arbitrary derived-metric inference is provided. JSON fingerprints identify representations, not truth.

Future candidates include more precise operation and aggregation contracts, improved metric qualifiers, optional pandas/scikit-learn and OpenTelemetry adapters, batch comparison and cross-language conformance fixtures. These are not implemented features.

## Development

~~~bash
python -m pip install -e ".[dev]"
python -m pytest
python -m ruff check src tests examples benchmarks
python -m mypy src/metrictype
python -m build
python -m twine check dist/*
~~~

The test suite checks the printed output of the Python examples in this README and the CLI example. CI runs on Linux, Windows and macOS. No package is automatically published.

## License

Apache-2.0. Created by [Eduardo J. Barrios](https://www.edujbarrios.com/) ([@edujbarrios](https://github.com/edujbarrios)).
