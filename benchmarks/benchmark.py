"""Reproducible microbenchmarks; output is measured on the current machine."""
from platform import platform, python_version
from timeit import repeat

from metrictype import Metric, MetricContext, MetricType, standard_registry

definition = MetricType("latency", unit="ms", aggregation="mean")
context = MetricContext(environment="cpu", protocol="http")
a = Metric(250, definition, context)
b = a.convert("s")
registry = standard_registry()
print(f"Environment: Python {python_version()} / {platform()}")
for name, fn in (
    ("construction", lambda: Metric(250, definition, context)),
    ("comparison", lambda: a.compare(b)),
    ("serialization", a.to_json),
    ("fingerprint", a.fingerprint),
    ("registry lookup", lambda: registry.get("latency", aggregation="mean")),
):
    timings = repeat(fn, number=1000, repeat=5)
    print(f"{name}: {min(timings) * 1000:.3f} us/op (best of 5 x 1000)")
