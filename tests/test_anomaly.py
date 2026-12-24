import numpy as np
import pandas as pd
import pytest

from onmt_assistant.models.anomaly import (
    IsolationForestDetector,
    ZScoreDetector,
    add_features,
    evaluate,
    inject_anomalies,
)


def series_synthetiques(seed: int = 0) -> pd.DataFrame:
    """3 séries saisonnières de 36 mois avec tendance et bruit de 3 %."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2023-01-01", periods=36, freq="MS")
    lignes = []
    for serie in ["arrivees_A", "arrivees_B", "nuitees_C"]:
        for i, d in enumerate(dates):
            saison = 1 + 0.4 * np.sin(2 * np.pi * d.month / 12)
            valeur = 1000 * saison * (1 + 0.012 * i) * (1 + rng.normal(0, 0.03))
            lignes.append({"serie": serie, "date": d, "valeur": valeur})
    return pd.DataFrame(lignes)


def test_injection_etiquette_les_points():
    data = inject_anomalies(series_synthetiques(), taux=0.05, seed=1)
    assert data["anomalie"].sum() == int(len(data) * 0.05)


def test_zscore_detecte_les_anomalies():
    data = add_features(inject_anomalies(series_synthetiques(), taux=0.05, seed=1))
    det = ZScoreDetector(seuil=3.5).fit(data)
    assert evaluate(data["anomalie"], det.predict(data))["f1"] >= 0.8


def test_isolation_forest_fonctionne():
    data = add_features(inject_anomalies(series_synthetiques(), taux=0.05, seed=1))
    pred = IsolationForestDetector(contamination=0.05).fit(data).predict(data)
    assert set(np.unique(pred)) <= {0, 1} and pred.sum() > 0


def test_evaluate():
    m = evaluate([1, 0, 1, 0], [1, 0, 0, 0])
    assert m == pytest.approx({"precision": 1.0, "recall": 0.5, "f1": 2 / 3})
