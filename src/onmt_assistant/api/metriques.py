"""Métriques métier exposées sur /metrics pour Prometheus.

Les métriques HTTP (requêtes, statuts, durées) sont ajoutées automatiquement par
prometheus-fastapi-instrumentator dans main.py. Ce module ajoute celles qui sont propres à
l'assistant : questions par agent, langue et refus, temps de réponse, erreurs de l'agent.
"""

from __future__ import annotations

from prometheus_client import Counter, Histogram

QUESTIONS = Counter(
    "onmt_questions_total",
    "Questions traitées par l'assistant, par agent, langue et refus",
    ["agent", "langue", "refus"],
)
ERREURS = Counter(
    "onmt_erreurs_agent_total",
    "Erreurs internes de l'agent (LLM, données...)",
)
DUREE = Histogram(
    "onmt_reponse_secondes",
    "Temps de calcul complet d'une réponse (LLM local inclus)",
    buckets=(0.1, 0.5, 1, 2, 5, 10, 20, 40, 60, 120),
)


def enregistrer(reponse: dict | None, duree_s: float) -> None:
    """Met à jour les métriques après une question (reponse=None en cas d'erreur)."""
    DUREE.observe(duree_s)
    if reponse is None:
        ERREURS.inc()
        return
    agents = reponse.get("agents") or ["Aucun"]
    QUESTIONS.labels(
        agent=agents[0],
        langue=reponse.get("langue", "inconnue"),
        refus=str(bool(reponse.get("refus"))).lower(),
    ).inc()
