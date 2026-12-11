# Collections, contracts and interoperability

A MetricCollection is an immutable mapping of application-defined keys to observations. Use keys such as "test_accuracy" and "api_p95" to align two reports. Missing keys are UNKNOWN, and a report passes only when all entries are EXACT or CONVERTIBLE. Use report.explain(), summary(), counts(), to_dict() and to_json().

A MetricContract maps keys to MetricRequirement instances, each declaring an expected MetricType, optional exact context values, and whether a sample count is required. Extra metrics fail by default; opt in to allow_extra=True when appropriate. Supported unit conversion is allowed. Contract checks are not comparisons against fabricated numeric baselines.

## Import results from pandas without an adapter dependency

~~~python
import pandas as pd
from metrictype import MetricCollection, MetricType

df = pd.DataFrame([
    {"key": "api_latency", "value": 250, "environment": "prod", "protocol": "http-v1"},
])
definitions = {
    "api_latency": MetricType("latency", unit="ms", aggregation="p95",
                              required_context=("environment", "protocol")),
}
metrics = MetricCollection.from_dataframe(
    df, definitions,
    context_columns={"environment": "environment", "protocol": "protocol"},
)
print(metrics["api_latency"].value)
~~~

~~~text
250
~~~

The example is also available as examples/pandas_report.py and is tested with pandas in a dedicated CI job. Use from_records for ordinary dictionaries or CSV records after explicit normalization of field types. Key alignment and context mappings must be explicit. The DataFrame adapter normalizes missing cells to None, rejects duplicate column names and still rejects missing or non-finite metric values. Use nullable integer dtypes for sample counts with missing cells. pandas is not needed to use MetricType.

## File-based CI

Use the runnable [report example](https://github.com/edujbarrios/metrictype/blob/main/examples/audit_report.py):

~~~bash
python examples/audit_report.py
metrictype compare-collections baseline.json candidate.json
metrictype check candidate.json --contract contract.json --json
~~~

The example intentionally contains an incompatible metric so both checks return exit status 1. Export schemas with metrictype schema --kind collection or --kind contract. The schemas describe structure; the engine enforces additional semantic constraints.

## Definition identity and aggregation lineage

A custom type may declare definition_id as a stable identifier for its formula, query or specification. Two known unequal identifiers are incompatible; a missing identifier on only one side yields UNKNOWN. A matching identifier is an assertion, not a proof of formula equivalence.

When pooling arithmetic means, declare disjoint=True and supply sample_partitions (globally unique labels within the dataset) whenever possible. All input observations must declare partitions if any does. The engine rejects overlapping declared partitions and repeated leaves, including nested aggregates and unit-converted duplicates. Different partition labels do not establish actual disjointness. Use the same ID for the same underlying partition; do not rely on arbitrary provenance URLs as sample IDs.
