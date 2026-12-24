import pandas as pd

from onmt_assistant.preprocessing.cleaning import clean_table, normalize_label


def test_normalize_label_variants():
    assert normalize_label("  Fès ") == "Fes"
    assert normalize_label("royaume uni") == "Royaume-Uni"
    assert normalize_label("Marrakech") == "Marrakech"
    assert normalize_label(42) == 42


def test_clean_table():
    raw = pd.DataFrame(
        {
            "Date": ["2025-01-15", "2025-01-01", None, "2025-02-01"],
            "Destination": ["Fès", "Fes", "Agadir", "Agadir"],
            "Nuitees": [100, 120, 50, -5],
        }
    )
    df = clean_table(raw)
    assert list(df.columns) == ["date", "destination", "nuitees"]
    # doublon Fes/Fès sur janvier fusionné, ligne sans date supprimée
    assert len(df) == 2
    assert df.loc[df.destination == "Fes", "nuitees"].item() == 120
    # valeur négative remplacée par NA
    assert df.loc[df.destination == "Agadir", "nuitees"].isna().all()
    assert df["date"].min() == pd.Timestamp("2025-01-01")
