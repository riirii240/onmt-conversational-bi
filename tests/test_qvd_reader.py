import pandas as pd
import pytest
from pyqvd import QvdTable

from onmt_assistant.data.qvd_reader import QvdReader


@pytest.fixture
def qvd_dir(tmp_path, arrivees):
    QvdTable.from_pandas(arrivees.assign(date=arrivees["date"].dt.date)).to_qvd(
        str(tmp_path / "arrivees.qvd")
    )
    return tmp_path


def test_list_tables(qvd_dir):
    assert QvdReader(qvd_dir).list_tables() == ["arrivees"]


def test_read_roundtrip(qvd_dir, arrivees):
    df = QvdReader(qvd_dir).read("arrivees")
    assert len(df) == len(arrivees)
    assert list(df.columns) == ["date", "marche", "arrivees"]
    assert pd.api.types.is_datetime64_any_dtype(df["date"])
    assert int(df["arrivees"].sum()) == 300


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        QvdReader(tmp_path).read("inexistant")
