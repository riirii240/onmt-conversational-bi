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
        causes.append("un recul des engagements de promotion")
    if sieges is not None and sieges < -0.05:
        causes.append("une baisse de la capacité aérienne")
    hypothese = " et ".join(causes) or "aucune cause interne identifiée dans les QVD"
    constats.append(
        {
            "agent": "Agent COMEX",
            "domaine": "performance",
            "constat": f"Alerte consolidée ({alerte['gravite']}) : {alerte['dimension']} — piste : "
            f"{hypothese}. Action proposée : revue ciblée de la promotion et de l'aérien.",
        }
    )
    return {**alerte, "collaboration": constats}


def filtrer_pour(alerte: dict, profil: str) -> dict:
    """Retire les constats des modules interdits au profil (cloisonnement entre agents)."""
    autorises = set(PROFILS.get(profil, {"performance"}))
    constats = [c for c in alerte.get("collaboration", []) if c["domaine"] in autorises]
    return {**alerte, "collaboration": constats}
