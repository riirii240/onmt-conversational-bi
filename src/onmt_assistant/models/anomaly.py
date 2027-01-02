"""Détection d'anomalies sur les séries mensuelles de KPI (exigence 9 du CPS : alertes).

Deux méthodes, comparées dans MLflow par scripts/train_anomaly.py :
- ZScoreDetector : écart robuste à la tendance et à la saisonnalité (référence explicable) ;
- IsolationForestDetector : forêt d'isolement sur plusieurs caractéristiques.

Les détecteurs sont non supervisés : les étiquettes (anomalies injectées + anomalies connues
des données de démonstration) servent uniquement à MESURER la qualité, jamais à entraîner.
"""

from __future__ import annotations

from typing import ClassVar

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import f1_score, precision_score, recall_score

FEATURES = ["ecart_saison", "variation_annuelle", "variation_mensuelle"]

# Anomalies déjà présentes dans les données de démo (scripts/generate_demo_data.py)
ANOMALIES_CONNUES = [("arrivees_Royaume-Uni", "2025-03-01"), ("nuitees_Fes", "2024-11-01")]


def load_series(engine) -> pd.DataFrame:
    """Séries mensuelles : arrivées par marché et nuitées par destination."""
    arr = engine.run(
        "SELECT 'arrivees_' || marche AS serie, date, arrivees AS valeur " "FROM arrivees"
    )
    nui = engine.run(
        "SELECT 'nuitees_' || destination AS serie, date, nuitees AS valeur " "FROM nuitees"
    )
    df = pd.concat([arr, nui], ignore_index=True)
    df["date"] = pd.to_datetime(df["date"])
    df["valeur"] = df["valeur"].astype(float)
    return df.sort_values(["serie", "date"]).reset_index(drop=True)


def inject_anomalies(df: pd.DataFrame, taux: float = 0.03, seed: int = 42) -> pd.DataFrame:
    """Multiplie une fraction des points par 0,3-0,6 (chute) ou 1,6-2,5 (pic) et les étiquette."""
    rng = np.random.default_rng(seed)
    out = df.copy()
    out["anomalie"] = 0
    for serie, date in ANOMALIES_CONNUES:
        out.loc[(out["serie"] == serie) & (out["date"] == pd.Timestamp(date)), "anomalie"] = 1
    n = max(1, int(len(out) * taux))
    idx = rng.choice(out.index.to_numpy(), size=n, replace=False)
    chute = rng.random(n) < 0.5
    facteurs = np.where(chute, rng.uniform(0.3, 0.6, n), rng.uniform(1.6, 2.5, n))
    out.loc[idx, "valeur"] = out.loc[idx, "valeur"].to_numpy() * facteurs
    out.loc[idx, "anomalie"] = 1
    return out


def _log_ratio(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.log(np.clip(a, 1e-9, None) / np.clip(b, 1e-9, None))


def _residus(g: pd.DataFrame) -> np.ndarray:
    """Résidu robuste : log(valeur) - tendance - effet du mois (médianes, donc peu sensibles
    à une anomalie isolée)."""
    y = np.log(np.clip(g["valeur"].to_numpy(float), 1e-9, None))
    t = np.arange(len(y))
    diffs = y[12:] - y[:-12]
    pente = float(np.median(diffs)) / 12 if len(diffs) else 0.0
    d = y - pente * t
    effet = pd.Series(d).groupby(g["date"].dt.month.to_numpy()).transform("median").to_numpy()
    r = d - effet
    return r - np.median(r)


def ecarts_a_l_attendu(df: pd.DataFrame) -> pd.DataFrame:
    """Ajoute, pour chaque point, la valeur attendue (tendance + saisonnalité) et l'écart en %.

    Une série trop courte (moins de 13 mois) n'a pas de saisonnalité estimable : écart nul.
    """
    out = df.sort_values(["serie", "date"]).reset_index(drop=True)
    out["ecart"] = 0.0
    for _, g in out.groupby("serie"):
        if len(g) >= 13:
            out.loc[g.index, "ecart"] = _residus(g)
    out["attendu"] = out["valeur"] / np.exp(out["ecart"])
    out["variation"] = np.exp(out["ecart"]) - 1
    return out


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.sort_values(["serie", "date"]).reset_index(drop=True)
    out["ecart_saison"] = 0.0
    out["variation_annuelle"] = 0.0
    out["variation_mensuelle"] = 0.0
    for _, g in out.groupby("serie"):
        v = g["valeur"].to_numpy(float)
        out.loc[g.index, "ecart_saison"] = _residus(g)
        annuelle = np.zeros(len(v))
        if len(v) > 12:
            annuelle[12:] = _log_ratio(v[12:], v[:-12])
        out.loc[g.index, "variation_annuelle"] = annuelle
        voisins = pd.Series(v).rolling(3, center=True, min_periods=2).median().to_numpy()
        out.loc[g.index, "variation_mensuelle"] = _log_ratio(v, voisins)
    out[FEATURES] = out[FEATURES].fillna(0.0)
    return out


class ZScoreDetector:
    """Anomalie si |écart robuste à la saisonnalité| > seuil (en écarts MAD)."""

    nom: ClassVar[str] = "zscore"

    def __init__(self, seuil: float = 3.5, plancher: float = 0.08) -> None:
        self.seuil = seuil
        self.plancher = plancher  # échelle minimale : évite de traiter le bruit comme anomalie
        self.centre_ = 0.0
        self.echelle_ = 1.0

    def params(self) -> dict:
        return {"seuil": self.seuil, "plancher": self.plancher}

    def fit(self, data: pd.DataFrame) -> ZScoreDetector:
        x = data["ecart_saison"]
        self.centre_ = float(x.median())
        self.echelle_ = max(float(1.4826 * (x - self.centre_).abs().median()), self.plancher)
        return self

    def score(self, data: pd.DataFrame) -> np.ndarray:
        return ((data["ecart_saison"] - self.centre_) / self.echelle_).abs().to_numpy()

    def predict(self, data: pd.DataFrame) -> np.ndarray:
        return (self.score(data) > self.seuil).astype(int)


class IsolationForestDetector:
    """Forêt d'isolement (scikit-learn) sur les trois caractéristiques."""

    nom: ClassVar[str] = "isolation_forest"

    def __init__(
        self, contamination: float = 0.03, n_estimators: int = 200, seed: int = 42
    ) -> None:
        self.contamination = contamination
        self.n_estimators = n_estimators
        self.model = IsolationForest(
            contamination=contamination, n_estimators=n_estimators, random_state=seed
        )

    def params(self) -> dict:
        return {"contamination": self.contamination, "n_estimators": self.n_estimators}

    def fit(self, data: pd.DataFrame) -> IsolationForestDetector:
        self.model.fit(data[FEATURES])
        return self

    def predict(self, data: pd.DataFrame) -> np.ndarray:
        return (self.model.predict(data[FEATURES]) == -1).astype(int)


def evaluate(y_true, y_pred) -> dict[str, float]:
    return {
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
    }
