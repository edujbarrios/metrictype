"""Optional interoperability test; pandas is not a core dependency."""
import pytest

from metrictype import MetricCollection, MetricContext, MetricRequirement, MetricType, Status

pd = pytest.importorskip("pandas")


def test_dataframe_records():
    df = pd.DataFrame([
        {"key": "api", "value": 250, "method": "http-v1", "n": 10},
        {"key": "db", "value": 80, "method": "sql-v1", "n": 20},
    ])
    definition = MetricType("latency", unit="ms", aggregation="mean",
                            required_context=("protocol",))
    collection = MetricCollection.from_dataframe(
        df, {"api": definition, "db": definition},
        context_columns={"protocol": "method"}, sample_count_column="n",
    )
    assert collection["api"].value == 250
    assert collection["db"].sample_count == 20
    assert MetricRequirement(definition, MetricContext(protocol="http-v1")).check(collection["api"]).status is Status.EXACT
    assert MetricCollection.from_json(collection.to_json()) == collection
    df.loc[0, "method"] = None
    incomplete = MetricCollection.from_dataframe(
        df, {"api": definition, "db": definition},
        context_columns={"protocol": "method"},
    )
    assert collection.compare(incomplete).counts()["UNKNOWN"] == 1


def test_dataframe_missing_values_and_duplicate_columns():
    t = MetricType("latency", unit="ms", aggregation="mean")
    df = pd.DataFrame({"key": ["a", "b"], "value": [1, 2],
                       "n": pd.Series([10, None], dtype="Int64")})
    c = MetricCollection.from_dataframe(df, {"a": t, "b": t}, sample_count_column="n")
    assert c["a"].sample_count == 10
    assert c["b"].sample_count is None
    with pytest.raises(ValueError):
        MetricCollection.from_dataframe(pd.DataFrame([["a", 1]], columns=["key", "key"]), {"a": t})
    df.loc[0, "value"] = None
    with pytest.raises(ValueError):
        MetricCollection.from_dataframe(df, {"a": t, "b": t})
