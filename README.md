# MetricType

**Numbers have values. Metrics should have types.**

MetricType is an open-source semantic type system for numerical observations. It checks whether two metrics can meaningfully be compared under a declared policy, rather than assuming that equal names or compatible units imply equal meaning.

A float does not tell you whether F1 is macro or weighted, whether latency is a mean or p95, or whether revenue was measured in different currencies. MetricType makes those distinctions explicit and produces machine-readable diagnostics.

## Install from source

Python 3.10+. No runtime dependencies. This is an early development version; it has not been published to PyPI.

~~~bash
git clone https://github.com/edujbarrios/metrictype.git
cd metrictype
python -m pip install -e .
metrictype --help
~~~

## Quickstart

~~~python
from metrictype import Metric, MetricContext, MetricType

context = MetricContext(dataset="benchmark", dataset_version="1",
                        split="test", protocol="v1")
macro = MetricType("f1_score", aggregation="macro", direction="maximize")
weighted = MetricType("f1_score", aggregation="weighted", direction="maximize")

a = Metric(0.92, macro, context)
b = Metric(0.96, weighted, context)

result = a.compare(b)
print(result.explain())
# INCOMPATIBLE
# [AGGREGATION_MISMATCH] aggregation: macro vs weighted
~~~

Matching names are not enough. For compatible latency measurements, unit conversion is exact:

~~~python
from metrictype import Metric, MetricType

old = Metric(250, MetricType("latency", unit="ms", aggregation="p95",
                            direction="minimize"))
new = Metric("0.2", MetricType("latency", unit="s", aggregation="p95",
                              direction="minimize"))

assert old.compare(new).status.value == "CONVERTIBLE"
assert old.difference(new).value == -50
print(old.relative_change(new).value)  # -1/5 (20% reduction)
~~~

In real applications declare the measurement context and required fields; omission in a custom definition means the caller has not established those requirements.

## Compatibility is policy-relative

| Status | Meaning |
| --- | --- |
| EXACT | Definitions and declared context agree; no conversion needed |
| CONVERTIBLE | Same semantics, supported linear unit conversion |
| CONDITIONAL | Explicit policy allows a known contextual difference |
| INCOMPATIBLE | Conflicting definitions, context or units |
| UNKNOWN | Required information is missing or unknown |

A conditional result is not unconditional permission to perform arithmetic. A caller must explicitly acknowledge it through the change function.

~~~python
from metrictype import Metric, MetricContext, MetricType, TEMPORAL, change

revenue = MetricType("revenue", unit="EUR", aggregation="sum",
                     required_context=("time_window", "population"))
jan = Metric(1000, revenue, MetricContext(time_window="2026-01", population="store"))
feb = Metric(1200, revenue, MetricContext(time_window="2026-02", population="store"))
assert jan.compare(feb, TEMPORAL).status.value == "CONDITIONAL"
print(change(jan, feb, "relative_change", TEMPORAL, acknowledge=True).value)  # 1/5
~~~

## Features

- Immutable definitions, contexts and observations; exact rational arithmetic.
- Operation-aware validation for differences, relative change, ratios and percentage points.
- Conservative pooling of arithmetic means with counts and explicit disjointness attestation.
- Explicit distinction between missing, unknown and not applicable context.
- Curated, extensible metric registry, versioned JSON interchange and SHA-256 fingerprints.
- CLI for inspection, validation, comparison, conversion and schema export.

## CLI

~~~bash
metrictype compare first.json second.json --json
metrictype convert first.json --unit s
metrictype validate first.json
metrictype schema
~~~

Exit codes: 0 success or unconditional compatibility, 1 conditional/unknown/incompatible comparison, 2 invalid input or operation.

## Documentation

- [Semantic specification](docs/specification.md)
- [Prior art and scope](docs/prior-art.md)
- [Examples](examples/)
- [Contributing](CONTRIBUTING.md)

## Limitations

This is a runtime semantic layer, not a static Python type checker, a metrics calculator or a proof that a measurement is correct. Comparability depends on declared metadata and policy; an undeclared methodological difference cannot be detected. The initial units are deliberately limited, currencies are opaque, and the registry is not a universal ontology. No implicit FX, nonlinear aggregation, uncertainty propagation or arbitrary derived-metric inference is provided. JSON fingerprints identify representations, not truth.

## Development

~~~bash
python -m pip install -e ".[dev]"
python -m pytest
python -m ruff check src tests examples benchmarks
python -m mypy src/metrictype
python -m build
python -m twine check dist/*
~~~

## Roadmap

Future candidates: explicit derivation rules, richer aggregation contracts, uncertainty propagation, optional pandas/scikit-learn and OpenTelemetry adapters, and cross-language conformance fixtures. These are not implemented features.

## License

Apache-2.0. Created by [Eduardo J. Barrios](https://www.edujbarrios.com/) ([@edujbarrios](https://github.com/edujbarrios)).
