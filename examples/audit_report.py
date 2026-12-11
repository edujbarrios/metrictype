"""Generate example reports and a contract; the candidate intentionally fails."""
from pathlib import Path

from metrictype import Metric, MetricCollection, MetricContract, MetricRequirement, MetricType

mean = MetricType("latency", unit="ms", aggregation="mean")
p95 = MetricType("latency", unit="ms", aggregation="p95")
count = MetricType("requests", unit="count", aggregation="count")
baseline = MetricCollection({"latency": Metric(100, mean), "requests": Metric(1000, count)})
candidate = MetricCollection({"latency": Metric(90, p95), "requests": Metric(1200, count)})
contract = MetricContract({"latency": MetricRequirement(mean), "requests": MetricRequirement(count)})
for path, obj in (("baseline.json", baseline), ("candidate.json", candidate), ("contract.json", contract)):
    Path(path).write_text(obj.to_json(), encoding="utf-8")
print(baseline.compare(candidate).explain())
print(contract.check(candidate).summary())
