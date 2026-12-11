from metrictype import Metric, MetricContext, MetricType, TEMPORAL, change

definition = MetricType("revenue", unit="EUR", aggregation="sum",
                        required_context=("time_window", "population"))
a = Metric(1000, definition, MetricContext(time_window="2026-01", population="store"))
b = Metric(1200, definition, MetricContext(time_window="2026-02", population="store"))
print(a.compare(b).explain())
print(change(a, b, "relative_change", TEMPORAL, acknowledge=True).to_dict())
