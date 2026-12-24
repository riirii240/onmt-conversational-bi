"""Faux agent : respecte le contrat de ask() en attendant le vrai agent (20 décembre)."""

from __future__ import annotations

import copy

REPONSE_EXEMPLE = {
    "reponse": "En 2025, le Maroc a accueilli 1 245 000 touristes français (+8 %).",
    "langue": "fr",
    "agents": ["Agent Marchés"],
    "etapes": [
        "Langue détectée : français",
        "Intention : question chiffrée -> outil SQL",
        "Table utilisée : arrivees",
        "Requête exécutée et vérifiée",
    ],
    "sql": "SELECT SUM(arrivees) FROM arrivees WHERE marche='France' AND year(date)=2025",
    "sources": [{"qvd": "arrivees.qvd", "filtres": "marche = France, année = 2025"}],
    "donnees": [
        {"mois": "2025-01", "arrivees": 98000},
        {"mois": "2025-02", "arrivees": 104000},
        {"mois": "2025-03", "arrivees": 112000},
    ],
    "graphique": {"type": "line", "x": "mois", "y": "arrivees"},
    "refus": False,
}


def ask(question: str, profil: str = "direction", historique: list[dict] | None = None) -> dict:
    """Renvoie toujours la même réponse (les chiffres sont fictifs)."""
    return copy.deepcopy(REPONSE_EXEMPLE)
