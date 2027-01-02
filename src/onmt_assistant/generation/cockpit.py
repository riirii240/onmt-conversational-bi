"""Bandeau de KPI affiché en haut de la page (effet « cockpit »), calculé sur les QVD."""

from __future__ import annotations
import os

from onmt_assistant.generation import indicateurs as ind

CARTES = [
    ("arrivees", "Arrivées", "arrivees", "arrivées"),
    ("nuitees", "Nuitées", "nuitees", "nuitées"),
    ("recettes", "Recettes", "recettes_mad", "MAD"),
]


def _mensuel(engine, table: str, colonne: str, annee: int) -> list[float]:
    df = engine.run(
        f"SELECT month(date) AS m, SUM({colonne}) AS v FROM {table} "
        f"WHERE year(date) = {int(annee)} GROUP BY m ORDER BY m"
    )
    return [float(v) for v in df["v"]]


def _affichage(valeur: float, unite: str) -> str:
    if unite == "MAD" and valeur >= 1e9:
        return f"{valeur / 1e9:.1f} Md MAD".replace(".", ",")
    if valeur >= 1e6:
        return f"{valeur / 1e6:.2f} M".replace(".", ",")
    return ind.nombre(valeur)


def cockpit(engine, nb_alertes: int = 0, annee: int | None = None) -> dict:
    presentes = ind.tables(engine)
    liste = ind.annees(engine)
    annee = annee or max(liste)
    cartes = []
    for table, libelle, colonne, unite in CARTES:
        if table not in presentes:
            continue
        actuel = ind.total(engine, table, annee)
        precedent = ind.total(engine, table, annee - 1) if annee - 1 in liste else 0.0
        cartes.append(
            {
                "cle": table,
                "libelle": libelle,
                "valeur": actuel,
                "affichage": _affichage(actuel, unite),
                "variation": (actuel / precedent - 1) if precedent else None,
                "serie": _mensuel(engine, table, colonne, annee),
                "source": f"{table}.qvd",
            }
        )
    if {"recettes", "arrivees"} <= presentes:
        arrivees = ind.total(engine, "arrivees", annee)
        depense = ind.total(engine, "recettes", annee) / arrivees if arrivees else 0.0
        cartes.append(
            {
                "cle": "dmt",
                "libelle": "Dépense / touriste",
                "valeur": depense,
                "affichage": f"{ind.nombre(depense)} MAD",
                "variation": None,
                "serie": [],
                "source": "recettes.qvd + arrivees.qvd",
            }
        )
    cartes.append(
        {
            "cle": "alertes",
            "libelle": "Alertes actives",
            "valeur": nb_alertes,
            "affichage": str(nb_alertes),
            "variation": None,
            "serie": [],
            "source": "surveillance proactive",
        }
    )
    return {"annee": annee, "cartes": cartes}
