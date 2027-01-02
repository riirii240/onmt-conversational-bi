"""Matrice BCG touristique et diagnostic Butler (exigence 13), calculés sur les QVD.

- Axe horizontal : part de marché (dans les arrivées ou les nuitées de l'année).
- Axe vertical : croissance annuelle (TCA) par rapport à l'année précédente.
- Quadrants : Vedettes (part et croissance fortes), Vaches à lait (part forte, croissance
  faible), Dilemmes (part faible, croissance forte), Poids morts (les deux faibles).
- Butler (cycle de vie d'une destination) : Développement, Consolidation, Stagnation, Déclin.
"""

from __future__ import annotations

from onmt_assistant.generation import indicateurs as ind

AXES = {"marches": "arrivees", "destinations": "nuitees"}


def quadrant(part: float, croissance: float, seuil_part: float, seuil_croissance: float) -> str:
    if part >= seuil_part:
        return "Vedette" if croissance >= seuil_croissance else "Vache à lait"
    return "Dilemme" if croissance >= seuil_croissance else "Poids mort"


def phase_butler(croissance: float) -> str:
    if croissance >= 0.10:
        return "Développement"
    if croissance >= 0.02:
        return "Consolidation"
    if croissance > -0.02:
        return "Stagnation"
    return "Déclin"


def matrice_bcg(engine, axe: str = "marches", annee: int | None = None) -> dict:
    table = AXES[axe]
    disponibles = ind.annees(engine, table)
    annee = annee if annee in disponibles else disponibles[-1]
    if annee - 1 not in disponibles:
        raise ValueError("Il faut deux années de données pour calculer la croissance.")
    courant = ind.repartition(engine, table, annee).set_index("cle")["valeur"]
    precedent = ind.repartition(engine, table, annee - 1).set_index("cle")["valeur"]
    total, total_prec = float(courant.sum()), float(precedent.sum())
    croissance_globale = total / total_prec - 1
    seuil_part = 1 / len(courant)  # part moyenne : au-dessus = part forte
    lignes = []
    for cle, valeur in courant.items():
        part = float(valeur) / total
        croissance = float(valeur) / float(precedent.get(cle, valeur)) - 1
        lignes.append(
            {
                "cle": cle,
                "part_pct": round(part * 100, 2),
                "croissance_pct": round(croissance * 100, 2),
                "quadrant": quadrant(part, croissance, seuil_part, croissance_globale),
                "phase_butler": phase_butler(croissance),
            }
        )
    lignes.sort(key=lambda ligne: -ligne["part_pct"])
    return {
        "annee": annee,
        "axe": axe,
        "croissance_globale_pct": round(croissance_globale * 100, 2),
        "donnees": lignes,
        "graphique": {"type": "scatter", "x": "part_pct", "y": "croissance_pct", "label": "cle"},
    }


def resume_bcg(matrice: dict) -> str:
    """Texte déterministe : quadrants et phases, sans aucun chiffre inventé."""
    nom = "marchés émetteurs" if matrice["axe"] == "marches" else "destinations"
    lignes = [
        f"Matrice BCG des {nom} en {matrice['annee']} (croissance de référence : "
        f"{matrice['croissance_globale_pct']:+.1f} %).".replace(".", ",", 1)
    ]
    pluriels = {
        "Vedette": "Vedettes",
        "Vache à lait": "Vaches à lait",
        "Dilemme": "Dilemmes",
        "Poids mort": "Poids morts",
    }
    for q, pluriel in pluriels.items():
        membres = [d["cle"] for d in matrice["donnees"] if d["quadrant"] == q]
        if membres:
            lignes.append(f"- {pluriel} : {', '.join(membres)}")
    declin = [d["cle"] for d in matrice["donnees"] if d["phase_butler"] == "Déclin"]
    if declin:
        lignes.append(f"Diagnostic Butler — en déclin : {', '.join(declin)}.")
    return "\n".join(lignes)
