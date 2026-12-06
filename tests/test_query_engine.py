import pytest

from onmt_assistant.data.query_engine import QueryEngine


@pytest.fixture
def engine(arrivees):
    return QueryEngine({"arrivees": arrivees}, max_rows=2)


def test_list_and_describe(engine):
    assert engine.list_tables() == ["arrivees"]
    assert set(engine.describe("arrivees")) == {"date", "marche", "arrivees"}


def test_aggregation(engine):
    df = engine.run(
        "SELECT marche, SUM(arrivees) AS total FROM arrivees "
        "GROUP BY marche ORDER BY total DESC"
    )
    assert df.iloc[0]["marche"] == "France"
    assert int(df.iloc[0]["total"]) == 220


def test_max_rows(engine):
    assert len(engine.run("SELECT * FROM arrivees")) == 2


def test_unknown_table(engine):
    with pytest.raises(KeyError):
        engine.describe("inconnue")


def test_export_parquet(engine, tmp_path):
    paths = engine.export_parquet(tmp_path)
    assert paths[0].name == "arrivees.parquet" and paths[0].exists()