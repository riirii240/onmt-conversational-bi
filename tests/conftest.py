import pandas as pd
import pytest


@pytest.fixture
def arrivees() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.date_range("2025-01-01", periods=3, freq="MS"),
            "marche": ["France", "Espagne", "France"],
            "arrivees": [100, 80, 120],
        }
    )
