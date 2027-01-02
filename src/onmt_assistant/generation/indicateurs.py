"""Indicateurs calculés directement en SQL sur les QVD (sans LLM) : totaux, répartitions,
croissance (TCA, TCAM), concentration (Herfindahl), inégalité (Gini), saisonnalité (ISM).

Ces calculs déterministes alimentent les notes stratégiques et les matrices : le LLM ne produit
jamais un chiffre, il ne commente que ceux-ci (exigence 26).
"""

from __future__ import annotations

import pandas as pd

# Tables et colonnes autorisées dans ces calculs (identifiants fixes, jamais saisis par l'usager)
MESURES = {
    "arrivees": ("arrivees", "marche"),
    "nuitees": ("nuitees", "destination"),
    "recettes": ("recettes_mad", None),
    "engagements": ("montant_mad", "rubrique"),
    "partenariats_aeriens": ("sieges", "compagnie"),
}


def tables(engine) -> set[str]:
    return set(engine.list_tables())


def annees(engine, table: str = "arrivees") -> list[int]:
    df = engine.run(f"SELECT DISTINCT year(date) AS a FROM {table} ORDER BY a")
    return [int(a) for a in df["a"]]


def total(engine, table: str, annee: int, condition: str = "TRUE") -> float:
    colonne = MESURES[table][0]
    df = engine.run(
        f"SELECT SUM({colonne}) AS v FROM {table} WHERE year(date) = {int(annee)} AND {condition}"
    )
    valeur = df["v"][0]
    return float(valeur) if pd.notna(valeur) else 0.0


def repartition(engine, table: str, annee: int) -> pd.DataFrame:
    colonne, dimension = MESURES[table]
    return engine.run(
        f"SELECT {dimension} AS cle, SUM({colonne}) AS valeur FROM {table} "
        f"WHERE year(date) = {int(annee)} GROUP BY {dimension} ORDER BY valeur DESC"
    )


def mensuel(engine, table: str, annee: int) -> pd.DataFrame:
    colonne = MESURES[table][0]
    return engine.run(
        f"SELECT month(date) AS mois, SUM({colonne}) AS valeur FROM {table} "
        f"WHERE year(date) = {int(annee)} GROUP BY mois ORDER BY mois"
    )


def tca(valeur: float, precedente: float) -> float | None:
    return valeur / precedente - 1 if precedente else None


def tcam(initiale: float, finale: float, nb_annees: int) -> float | None:
    if not initiale or nb_annees <= 0:
        return None
    return (finale / initiale) ** (1 / nb_annees) - 1


def herfindahl(valeurs: list[float]) -> float:
    somme = sum(valeurs)
    return sum((v / somme) ** 2 for v in valeurs) if somme else 0.0


def gini(valeurs: list[float]) -> float:
    tries = sorted(valeurs)
    n, somme = len(tries), sum(tries)
    if n < 2 or not somme:
        return 0.0
    cumul = sum((i + 1) * v for i, v in enumerate(tries))
    return (2 * cumul) / (n * somme) - (n + 1) / n


def ism(valeurs_mensuelles: list[float]) -> float:
    moyenne = sum(valeurs_mensuelles) / len(valeurs_mensuelles) if valeurs_mensuelles else 0
    return max(valeurs_mensuelles) / moyenne if moyenne else 0.0


def nombre(v: float) -> str:
    return f"{v:,.0f}".replace(",", " ")


def pourcent(v: float | None) -> str:
    return "n.d." if v is None else f"{v:+.1%}".replace(".", ",")
