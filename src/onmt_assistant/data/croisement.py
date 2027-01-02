"""Injection d'une source CSV et vérification croisée avec les QVD (exigence 11).

Le CSV est reconnu d'après ses colonnes (arrivées par marché ou nuitées par destination), puis
comparé ligne à ligne au QVD : lignes identiques, lignes nouvelles absentes du QVD, et lignes
divergentes (écart > 2 %). Aucune donnée du QVD n'est modifiée : c'est un contrôle.
"""

from __future__ import annotations

import io

import pandas as pd

SCHEMAS = {
    "arrivees": (["date", "marche"], "arrivees"),
    "nuitees": (["date", "destination"], "nuitees"),
}
TOLERANCE = 0.02


def reconnaitre(colonnes: list[str]) -> str | None:
    noms = {c.strip().lower() for c in colonnes}
    return next((t for t, (cles, v) in SCHEMAS.items() if {*cles, v} <= noms), None)


def verifier_csv(contenu: str, engine) -> dict:
    csv = pd.read_csv(io.StringIO(contenu))
    csv.columns = [c.strip().lower() for c in csv.columns]
    table = reconnaitre(list(csv.columns))
    if table is None:
        colonnes = " ; ".join(f"{', '.join(c)}, {v}" for c, v in SCHEMAS.values())
        raise ValueError(f"Colonnes non reconnues. Formats acceptés : {colonnes}")
    cles, valeur = SCHEMAS[table]
    csv["date"] = pd.to_datetime(csv["date"]).dt.to_period("M").dt.to_timestamp()
    qvd = engine.run(f"SELECT {', '.join(cles)}, {valeur} FROM {table}")
    qvd["date"] = pd.to_datetime(qvd["date"]).dt.to_period("M").dt.to_timestamp()
    fusion = csv[[*cles, valeur]].merge(
        qvd, on=cles, how="left", suffixes=("_csv", "_qvd"), indicator=True
    )
    nouvelles = fusion[fusion["_merge"] == "left_only"]
    communes = fusion[fusion["_merge"] == "both"].copy()
    communes["ecart"] = communes[f"{valeur}_csv"] / communes[f"{valeur}_qvd"] - 1
    divergentes = communes[communes["ecart"].abs() > TOLERANCE]

    def decrire(ligne) -> dict:
        return {"cle": ligne[cles[1]], "date": f"{ligne['date']:%Y-%m}"}

    rapport = {
        "table": table,
        "lignes": len(csv),
        "identiques": int(len(communes) - len(divergentes)),
        "nouvelles": [
            {**decrire(r), "csv": float(r[f"{valeur}_csv"])} for _, r in nouvelles.iterrows()
        ],
        "divergentes": [
            {
                **decrire(r),
                "csv": float(r[f"{valeur}_csv"]),
                "qvd": float(r[f"{valeur}_qvd"]),
                "ecart": round(float(r["ecart"]), 4),
            }
            for _, r in divergentes.iterrows()
        ],
    }
    rapport["message"] = (
        f"CSV reconnu comme « {table} » : {rapport['lignes']} ligne(s), "
        f"{rapport['identiques']} identique(s) au QVD, {len(rapport['nouvelles'])} nouvelle(s), "
        f"{len(rapport['divergentes'])} divergente(s) (écart > {TOLERANCE:.0%})."
    )
    return rapport
