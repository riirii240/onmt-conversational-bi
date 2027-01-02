"""Collaboration autonome entre agents sur une alerte (exigence 8 du CPS).

1. L'Agent Saisonnalité ou l'Agent Marchés détecte l'anomalie (monitoring/anomaly.py).
2. L'Agent Budget vérifie les engagements de promotion du même mois (module Finance).
3. L'Agent Connectivité vérifie les sièges aériens programmés (module Commercial).
4. L'Agent COMEX consolide les constats en une alerte unique avec une action proposée.

Chaque constat porte son domaine de données : un profil sans accès au module Finance ne voit
pas le constat de l'Agent Budget (cloisonnement maintenu même entre agents, exigence 23).
"""

from __future__ import annotations

from onmt_assistant.agent.guardrails import PROFILS


def _ecart_mensuel(engine, table: str, colonne: str, mois: str) -> float | None:
    """Écart du mois par rapport à la moyenne mensuelle des 12 mois précédents."""
    if table not in engine.list_tables():
        return None
    df = engine.run(
        f"SELECT strftime(date, '%Y-%m') AS m, SUM({colonne}) AS v FROM {table} "
        "GROUP BY m ORDER BY m"
    )
    if mois not in set(df["m"]):
        return None
    position = int(df.index[df["m"] == mois][0])
    historique = df["v"].iloc[max(0, position - 12) : position]
    if historique.empty or not historique.mean():
        return None
    return float(df["v"].iloc[position]) / float(historique.mean()) - 1


def _synthese(alerte: dict, causes: list[dict], masquees: bool) -> str:
    """Texte de l'Agent COMEX, construit uniquement avec les causes visibles par le profil."""
    if causes:
        piste = " et ".join(c["texte"] for c in causes)
    elif masquees:
        piste = "analyse des causes internes réservée aux profils habilités"
    else:
        piste = "aucune cause interne identifiée dans les QVD"
    return (
        f"Alerte consolidée ({alerte['gravite']}) : {alerte['dimension']} — piste : {piste}. "
        "Action proposée : revue ciblée de la promotion et de l'aérien."
    )


def consolider(alerte: dict, engine) -> dict:
    """Ajoute à l'alerte les constats des autres agents et la synthèse de l'Agent COMEX."""
    constats = [{"agent": alerte["agent"], "domaine": "performance", "constat": alerte["message"]}]
    budget = _ecart_mensuel(engine, "engagements", "montant_mad", alerte["date"])
    if budget is not None:
        sens = "en baisse" if budget < -0.05 else "stables" if budget < 0.05 else "en hausse"
        constats.append(
            {
                "agent": "Agent Budget",
                "domaine": "finance",
                "constat": f"Engagements de promotion {sens} ce mois-ci "
                f"({budget:+.0%} vs moyenne des 12 mois précédents).".replace("%", " %"),
            }
        )
    sieges = _ecart_mensuel(engine, "partenariats_aeriens", "sieges", alerte["date"])
    if sieges is not None:
        constats.append(
            {
                "agent": "Agent Connectivité",
                "domaine": "commercial",
                "constat": f"Sièges aériens programmés : {sieges:+.0%} vs moyenne des 12 mois "
                "précédents.".replace("%", " %"),
            }
        )
    causes = []
    if budget is not None and budget < -0.05:
        causes.append({"domaine": "finance", "texte": "un recul des engagements de promotion"})
    if sieges is not None and sieges < -0.05:
        causes.append({"domaine": "commercial", "texte": "une baisse de la capacité aérienne"})
    constats.append(
        {
            "agent": "Agent COMEX",
            "domaine": "performance",
            "causes": causes,
            "constat": _synthese(alerte, causes, masquees=False),
        }
    )
    return {**alerte, "collaboration": constats}


def filtrer_pour(alerte: dict, profil: str) -> dict:
    """Retire les constats des modules interdits au profil (cloisonnement entre agents)."""
    autorises = set(PROFILS.get(profil, {"performance"}))
    constats = []
    for c in alerte.get("collaboration", []):
        if c["domaine"] not in autorises:
            continue
        c = dict(c)
        if "causes" in c:
            visibles = [x for x in c["causes"] if x["domaine"] in autorises]
            c["constat"] = _synthese(alerte, visibles, masquees=len(visibles) < len(c["causes"]))
            c.pop("causes")
        constats.append(c)
    return {**alerte, "collaboration": constats}
