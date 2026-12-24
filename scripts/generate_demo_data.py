"""Génère des données touristiques de démonstration au format QVD dans data/raw/.

Les ordres de grandeur sont calibrés sur les statistiques publiques de l'Observatoire
du Tourisme (data.gov.ma, observatoiredutourisme.ma). Ce ne sont PAS les données réelles
de l'ONMT. Graine fixe => résultats reproductibles.

Usage :  python scripts/generate_demo_data.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from pyqvd import QvdTable

SEED = 42
START, MONTHS = "2023-01-01", 36
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

# Part approximative de chaque marché dans les arrivées mensuelles (~1,2 M / mois)
MARCHES = {
    "MRE": 0.45,
    "France": 0.17,
    "Espagne": 0.10,
    "Royaume-Uni": 0.05,
    "Allemagne": 0.03,
    "Italie": 0.03,
    "Belgique": 0.02,
    "Pays-Bas": 0.02,
    "Etats-Unis": 0.02,
    "Portugal": 0.01,
    "Chine": 0.01,
    "Autres": 0.09,
}
# Part des nuitées par destination (~2,3 M nuitées / mois) et taux d'occupation moyen
DESTINATIONS = {
    "Marrakech": (0.37, 0.58),
    "Agadir": (0.22, 0.60),
    "Casablanca": (0.09, 0.52),
    "Tanger": (0.07, 0.45),
    "Fes": (0.05, 0.40),
    "Rabat": (0.04, 0.43),
    "Essaouira": (0.03, 0.50),
    "Ouarzazate": (0.02, 0.35),
    "Dakhla": (0.02, 0.55),
    "Tetouan": (0.02, 0.38),
}
RUBRIQUES = [
    "Promotion digitale",
    "Partenariats aeriens",
    "Salons et evenements",
    "Relations presse",
    "Fonctionnement",
]
ROUTES = [
    ("Ryanair", "Paris-Marrakech"),
    ("Ryanair", "Madrid-Agadir"),
    ("easyJet", "Londres-Marrakech"),
    ("Royal Air Maroc", "New York-Casablanca"),
    ("Transavia", "Amsterdam-Agadir"),
    ("Royal Air Maroc", "Pekin-Casablanca"),
]

# Anomalies volontaires pour tester le monitoring (phase 9)
ANOMALIES = [("arrivees", "Royaume-Uni", "2025-03-01", 2.5), ("nuitees", "Fes", "2024-11-01", 0.35)]


def _months() -> pd.DatetimeIndex:
    return pd.date_range(START, periods=MONTHS, freq="MS")


def _season(month: int) -> float:
    """Saisonnalité : pics en été (MRE) et en fin d'année."""
    return {
        1: 0.80,
        2: 0.80,
        3: 0.95,
        4: 1.00,
        5: 0.95,
        6: 1.05,
        7: 1.45,
        8: 1.55,
        9: 1.00,
        10: 1.00,
        11: 0.85,
        12: 1.00,
    }[month]


def _trend(i: int) -> float:
    return 1.0 + 0.012 * i  # environ +15 % par an


def build_arrivees(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for i, d in enumerate(_months()):
        for marche, part in MARCHES.items():
            val = 1_200_000 * part * _season(d.month) * _trend(i) * rng.normal(1, 0.05)
            rows.append({"date": d.date(), "marche": marche, "arrivees": int(val)})
    return pd.DataFrame(rows)


def build_nuitees(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for i, d in enumerate(_months()):
        for dest, (part, occ) in DESTINATIONS.items():
            n = 2_300_000 * part * _season(d.month) * _trend(i) * rng.normal(1, 0.05)
            t = min(0.95, occ * _season(d.month) ** 0.5 * rng.normal(1, 0.03))
            rows.append(
                {
                    "date": d.date(),
                    "destination": dest,
                    "nuitees": int(n),
                    "taux_occupation": round(t * 100, 1),
                }
            )
    return pd.DataFrame(rows)


def build_recettes(rng: np.random.Generator) -> pd.DataFrame:
    rows = [
        {
            "date": d.date(),
            "recettes_mad": int(9_000_000_000 * _season(d.month) * _trend(i) * rng.normal(1, 0.04)),
        }
        for i, d in enumerate(_months())
    ]
    return pd.DataFrame(rows)


def build_engagements(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for d in _months():
        for r in RUBRIQUES:
            rows.append(
                {
                    "date": d.date(),
                    "rubrique": r,
                    "montant_mad": int(rng.uniform(2, 25) * 1_000_000),
                }
            )
    return pd.DataFrame(rows)


def build_partenariats(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for i, d in enumerate(_months()):
        for compagnie, route in ROUTES:
            sieges = 6000 * _season(d.month) * _trend(i) * rng.normal(1, 0.08)
            rows.append(
                {"date": d.date(), "compagnie": compagnie, "route": route, "sieges": int(sieges)}
            )
    return pd.DataFrame(rows)


def inject_anomalies(tables: dict[str, pd.DataFrame]) -> None:
    for table, key, date, factor in ANOMALIES:
        df = tables[table]
        col_key = "marche" if table == "arrivees" else "destination"
        mask = (df[col_key] == key) & (df["date"] == pd.Timestamp(date).date())
        df.loc[mask, table] = (df.loc[mask, table] * factor).astype(int)


def main() -> None:
    rng = np.random.default_rng(SEED)
    tables = {
        "arrivees": build_arrivees(rng),
        "nuitees": build_nuitees(rng),
        "recettes": build_recettes(rng),
        "engagements": build_engagements(rng),
        "partenariats_aeriens": build_partenariats(rng),
    }
    inject_anomalies(tables)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        path = OUT_DIR / f"{name}.qvd"
        QvdTable.from_pandas(df).to_qvd(str(path))
        print(f"OK  {path.name:<26} {len(df):>5} lignes")


if __name__ == "__main__":
    main()
