"""Détection proactive des anomalies sur les KPI (exigence 9 du CPS : alertes sans requête).

Chaque série mensuelle (arrivées par marché, nuitées par destination) est comparée à sa valeur
attendue, estimée par une tendance et une saisonnalité robustes (médianes). Un écart récent
supérieur au seuil (15 % par défaut, valeur du CPS) déclenche une alerte datée, chiffrée et sourcée.
"""

from __future__ import annotations

import pandas as pd

from onmt_assistant.models.anomaly import ecarts_a_l_attendu

AGENTS = {"arrivees": "Agent Marchés", "nuitees": "Agent Saisonnalité"}
LIBELLES = {"arrivees": "arrivées", "nuitees": "nuitées"}
MOIS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


def _nombre(v: float) -> str:
    return f"{v:,.0f}".replace(",", " ")


def gravite(variation: float) -> str:
    ecart = abs(variation)
    if ecart >= 0.30:
        return "critique"
    if ecart >= 0.20:
        return "élevée"
    return "modérée"


def detecter_alertes(
    series: pd.DataFrame, seuil: float = 0.15, mois_recents: int = 3
) -> list[dict]:
    """Alertes sur les derniers mois de chaque série (les plus fortes en premier)."""
    data = ecarts_a_l_attendu(series)
    alertes = []
    for serie, g in data.groupby("serie"):
        indicateur, _, dimension = serie.partition("_")
        for ligne in g.tail(mois_recents).itertuples():
            if abs(ligne.variation) < seuil:
                continue
            date = pd.Timestamp(ligne.date)
            sens = "Baisse" if ligne.variation < 0 else "Hausse"
            periode = f"{MOIS[date.month - 1]} {date.year}"
            libelle = LIBELLES.get(indicateur, indicateur)
            alertes.append(
                {
                    "id": f"{serie}:{date:%Y-%m}",
                    "serie": serie,
                    "indicateur": indicateur,
                    "dimension": dimension,
                    "date": f"{date:%Y-%m}",
                    "valeur": round(float(ligne.valeur)),
                    "attendu": round(float(ligne.attendu)),
                    "variation": round(float(ligne.variation), 4),
                    "gravite": gravite(ligne.variation),
                    "agent": AGENTS.get(indicateur, "Agent Connaissances"),
                    "qvd": f"{indicateur}.qvd",
                    "message": (
                        f"{sens} de {abs(ligne.variation):.1%} des {libelle}"
                        f" ({dimension}) en {periode} : {_nombre(ligne.valeur)} au lieu de "
                        f"{_nombre(ligne.attendu)} attendus (tendance + saisonnalité)."
                    ).replace(".", ",", 1),
                }
            )
    return sorted(alertes, key=lambda a: -abs(a["variation"]))
