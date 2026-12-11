# MetricType

**A linter for numerical results.**

Ruff checks your Python code. MetricType checks the meaning of the numbers that code produces.

A model reports F1 = 0.92 yesterday and F1 = 0.96 today. The numbers look better, but yesterday used macro F1 and today used weighted F1. The subtraction is valid Python; the conclusion is not justified.

MetricType catches declared semantic mismatches, missing measurement context and incompatible units **before results reach dashboards, reports or CI decisions**.

| Results | What MetricType detects |
| --- | --- |
| Macro F1 vs weighted F1 | Different aggregation |
| Test accuracy vs validation accuracy | Different evaluation split |
| p95 latency in ms vs seconds | Unit conversion required |
| Revenue in EUR vs USD | Incompatible currencies |

## Try it in 30 seconds

Python 3.10+. No runtime dependencies. Apache-2.0.

~~~bash
git clone https://github.com/edujbarrios/metrictype.git
cd metrictype
pip install -e .
metrictype lint examples/lint/candidate.json --baseline examples/lint/baseline.json
~~~

~~~text
comparison/f1: ERROR [AGGREGATION_MISMATCH] aggregation: macro vs weighted
  Hint: Recompute both values with the same aggregation.
2 metrics checked; 1 errors, 0 warnings, 0 info
~~~

Exit status 1: the candidate report fails semantic linting. The accuracy comparison passes; only the problematic metric is reported.

## How it works

Export your existing metrics with explicit metadata. For common metrics, the built-in registry provides domain constraints and required context. Shared metadata can be declared once for a whole report.

~~~json
{
  "format": "metrictype-results-v1",
  "context": {
    "dataset": "benchmark",
    "dataset_version": "1",
    "split": "test",
    "protocol": "v1"
  },
  "metrics": {
    "f1": {
      "name": "f1_score",
      "aggregation": "macro",
      "unit": "ratio",
      "value": "0.92"
    }
  }
}
~~~

Lint a single file, compare with a baseline, or enforce a reusable contract:

~~~bash
metrictype lint results.json
metrictype lint results.json --baseline baseline.json
metrictype lint results.json --contract contract.json --format github
~~~

Errors and warnings fail by default; informational conversion notices do not. Use --fail-on error to allow warnings explicitly, or --format json for automation.

## Python API

~~~python
from metrictype import Metric, MetricContext, standard_registry

registry = standard_registry()
context = MetricContext(environment="prod", protocol="load-test-v1",
                        time_window="same-window")
latency = registry.get("latency", aggregation="p95")
baseline = Metric(250, latency, context)
candidate = Metric(200, latency, context).convert("s")

print(baseline.compare(candidate).status.value)
print(f"Change: {baseline.relative_change(candidate).value * 100}%")
~~~

~~~text
CONVERTIBLE
Change: -20%
~~~

The API also supports named metric collections, custom definitions, semantic contracts, exact rational arithmetic, percentage-point changes and conservative pooling of arithmetic means.

## Where it fits

scikit-learn, PyTorch, pandas, SQL and monitoring tools produce the numbers. MetricType acts as a semantic quality gate between those results and downstream consumers. It does not replace metric calculation or tracking libraries.

- [Lint rules, compact format and CI guide](https://github.com/edujbarrios/metrictype/blob/main/docs/lint.md)
- [More Python examples and outputs](https://github.com/edujbarrios/metrictype/blob/main/docs/examples.md)
- [Collections, contracts and pandas](https://github.com/edujbarrios/metrictype/blob/main/docs/collections.md)
- [Semantic specification](https://github.com/edujbarrios/metrictype/blob/main/docs/specification.md)
- [Prior art](https://github.com/edujbarrios/metrictype/blob/main/docs/prior-art.md)

MetricType checks declared semantics, not the truth of measurements. It cannot infer missing methodology from bare numbers or prove statistical significance. Version 0.1.0 is under development; not yet published to PyPI.

Apache-2.0 · [Eduardo J. Barrios](https://www.edujbarrios.com/) · [@edujbarrios](https://github.com/edujbarrios)
