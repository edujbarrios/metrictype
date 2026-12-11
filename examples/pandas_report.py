"""Optional example: import pandas records without a mandatory dependency."""
import pandas as pd

from metrictype import MetricCollection, MetricType

df = pd.DataFrame([
    {"key": "api_latency", "value": 250, "environment": "prod", "protocol": "http-v1"},
])
definitions = {
    "api_latency": MetricType("latency", unit="ms", aggregation="p95",
                              required_context=("environment", "protocol")),
}
metrics = MetricCollection.from_records(
    df.to_dict(orient="records"), definitions,
    context_columns={"environment": "environment", "protocol": "protocol"},
)
print(metrics["api_latency"].value)
