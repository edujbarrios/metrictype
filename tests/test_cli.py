from importlib.resources import files
import json

import jsonschema
from metrictype import Metric, MetricType
from metrictype.cli import main


def test_schema_and_cli(tmp_path, capsys):
    a = Metric(200, MetricType("latency", unit="ms", aggregation="p95"))
    schema = json.loads(files("metrictype").joinpath("metric.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(a.to_dict(), schema)
    p = tmp_path / "a.json"
    q = tmp_path / "b.json"
    p.write_text(a.to_json(), encoding="utf-8")
    q.write_text(a.convert("s").to_json(), encoding="utf-8")
    assert main(["compare", str(p), str(q), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "CONVERTIBLE"
    assert main(["validate", str(p)]) == 0
    assert main(["convert", str(p), "--unit", "USD"]) == 2
    assert main(["compare", str(p), str(tmp_path / "missing.json")]) == 2
    assert main(["schema"]) == 0
