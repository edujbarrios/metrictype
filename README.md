# MetricType

**Numbers have values. Metrics should have types.**

MetricType is a semantic type system and compatibility checker for numerical metrics. It prevents misleading comparisons in experiments, dashboards and data pipelines by checking **what numbers mean**, not just what they are.

## The problem

Python can subtract any two floats. It cannot tell whether that subtraction makes sense:

| Baseline | Candidate | Safe to compare? |
| --- | --- | --- |
| 92% macro F1 | 96% weighted F1 | No: different aggregation |
| 250 ms p95 latency | 0.2 s p95 latency | Yes: convert units, if context agrees |
| 90% test accuracy | 95% validation accuracy | No: different evaluation splits |
| EUR 1,000 in January | EUR 1,200 in February | Conditional: explicitly allow different periods |

MetricType wraps already-computed values with their definition, unit, aggregation and measurement context. It then checks compatibility, explains conflicts, performs justified arithmetic and validates entire reports against reusable contracts.

It complements pandas, scikit-learn, PyTorch and SQL. It does not calculate the original metrics or verify that supplied measurements are true.

## Install from source

Python 3.10+. Zero runtime dependencies. Open source under Apache-2.0.

~~~bash
git clone https://github.com/edujbarrios/metrictype.git
cd metrictype
pip install -e .
~~~

Version 0.1.0 is under development; not yet published to PyPI.

## Quickstart

~~~python
from metrictype import Metric, MetricContext, standard_registry

registry = standard_registry()
context = MetricContext(
    dataset="benchmark", dataset_version="1",
    split="test", protocol="v1",
)
a = Metric(.92, registry.get("f1_score", aggregation="macro"), context)
b = Metric(.96, registry.get("f1_score", aggregation="weighted"), context)

print(a.compare(b).explain())
~~~

~~~text
INCOMPATIBLE
[AGGREGATION_MISMATCH] aggregation: macro vs weighted
~~~

Instead of silently reporting a four-point improvement, MetricType identifies why that comparison is unjustified.

## Compare and calculate

~~~python
from metrictype import Metric, MetricContext, standard_registry

latency = standard_registry().get("latency", aggregation="p95")
context = MetricContext(environment="prod", protocol="load-test-v1",
                        time_window="same-window")
a = Metric(250, latency, context)
b = Metric(200, latency, context).convert("s")

print(a.compare(b).status.value)
print(f"Change: {a.relative_change(b).value * 100}%")
~~~

~~~text
CONVERTIBLE
Change: -20%
~~~

Supported arithmetic includes differences, ratios, relative change, percentage points and weighted pooling of arithmetic means. Missing required information produces UNKNOWN rather than silent approval.

## Audit an entire report

~~~python
from metrictype import Metric, MetricCollection, MetricType

mean = MetricType("latency", unit="ms", aggregation="mean")
p95 = MetricType("latency", unit="ms", aggregation="p95")
count = MetricType("requests", unit="count", aggregation="count")

before = MetricCollection({"latency": Metric(100, mean),
                           "requests": Metric(1000, count)})
after = MetricCollection({"latency": Metric(90, p95),
                          "requests": Metric(1200, count)})
print(before.compare(after).summary())
~~~

~~~text
latency: INCOMPATIBLE
requests: EXACT
FAIL
~~~

Named keys align observations across reports; missing metrics are flagged. Results are available as structured JSON for dashboards and CI.

## Enforce a semantic contract

~~~python
from metrictype import (
    Metric, MetricCollection, MetricContext, MetricContract,
    MetricRequirement, standard_registry,
)

accuracy = standard_registry().get("accuracy", aggregation="identity")
contract = MetricContract({
    "accuracy": MetricRequirement(accuracy, MetricContext(split="test")),
})
results = MetricCollection({
    "accuracy": Metric(.95, accuracy, MetricContext(
        dataset="benchmark", dataset_version="1",
        split="validation", protocol="v1",
    )),
})
print(contract.check(results).explain())
~~~

~~~text
accuracy: INCOMPATIBLE
[CONTEXT_MISMATCH] split: Expected test, got validation
FAIL
~~~

Save reports and contracts as versioned JSON, then use them as a CI gate:

~~~bash
metrictype compare-collections baseline.json candidate.json
metrictype check results.json --contract contract.json
~~~

Exit codes: 0 pass, 1 semantic failure or missing information, 2 invalid input.

## Compatibility states

| State | Meaning |
| --- | --- |
| EXACT | Declared semantics agree |
| CONVERTIBLE | Supported unit conversion required |
| CONDITIONAL | Policy acknowledges a context difference; arithmetic needs explicit consent |
| INCOMPATIBLE | Conflicting semantics |
| UNKNOWN | Required information is missing |

## Documentation

- [More examples and outputs](https://github.com/edujbarrios/metrictype/blob/main/docs/examples.md)
- [Collections, contracts and pandas workflow](https://github.com/edujbarrios/metrictype/blob/main/docs/collections.md)
- [Semantic specification](https://github.com/edujbarrios/metrictype/blob/main/docs/specification.md)
- [Prior art and limitations](https://github.com/edujbarrios/metrictype/blob/main/docs/prior-art.md)
- [Contributing](https://github.com/edujbarrios/metrictype/blob/main/CONTRIBUTING.md)

MetricType uses exact rational arithmetic and an extensible registry. Its guarantees depend on declared metadata and operation rules; it cannot detect hidden differences or prove the underlying data is correct. The alpha intentionally avoids implicit currency conversion, arbitrary nonlinear aggregation and unsupported statistical claims.

Apache-2.0 · [Eduardo J. Barrios](https://www.edujbarrios.com/) · [@edujbarrios](https://github.com/edujbarrios)
