from metrictype import Metric, MetricContext, MetricType, standard_registry

registry = standard_registry()
context = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="v1")
a = Metric(.92, registry.get("f1_score", aggregation="macro"), context)
b = Metric(.96, registry.get("f1_score", aggregation="weighted"), context)
print(a.compare(b).explain())

latency = MetricType("latency", unit="ms", aggregation="p95", direction="minimize")
old = Metric(250, latency)
new = Metric(200, latency)
print(old.relative_change(new).to_dict())
