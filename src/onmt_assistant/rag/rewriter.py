"""Reformulation de la question avant la recherche (query rewriting), seulement si utile."""
from __future__ import annotations

import re

from onmt_assistant.llm.router import ModelRouter

SYSTEM = ("Tu reformules des questions sur le tourisme au Maroc pour un moteur de recherche. "
          "Tu réponds uniquement par la question reformulée, en français, sur une seule ligne, "
          "sans explication. Villes en alphabet latin sans accents. Acronymes inchangés.")

# Exemples (few-shot) : montrent au petit modèle le format exact attendu
EXEMPLES = """Exemples :
Question : واش كاين معطيات على مراكش ؟
Reformulation : Y a-t-il des données sur Marrakech ?
Question : chhal dyal touristes jaw mn spanya f 2025 ?
Reformulation : Combien de touristes espagnols sont arrivés en 2025 ?
Historique : Combien de touristes français en 2025 ?
Question : et pour l'année d'avant ?
Reformulation : Combien de touristes français en 2024 ?"""

ARABE = re.compile(r"[\u0600-\u06FF]")
DARIJA_LATIN = {"chhal", "ch7al", "wach", "bghit", "dyal", "dial", "kifach", "fin", "mn", "jaw"}
# mots qui montrent que le modèle a recopié la consigne au lieu de répondre
MOTS_INTERDITS = ("reformul", "acronyme", "historique", "alphabet")


def needs_rewrite(question: str, historique: list[str] | None = None) -> bool:
    """On ne reformule que si c'est utile : arabe, darija latine, ou conversation en cours."""
    mots = set(re.findall(r"\w+", question.lower()))
    return bool(ARABE.search(question) or mots & DARIJA_LATIN or historique)


class QueryRewriter:
    """Utilise le petit modèle (rapide) pour normaliser la question quand c'est nécessaire."""

    def __init__(self, router: ModelRouter) -> None:
        self.router = router

    def rewrite(self, question: str, historique: list[str] | None = None) -> str:
        if not needs_rewrite(question, historique):
            return question
        contexte = f"Historique : {' | '.join(historique[-3:])}\n" if historique else ""
        prompt = f"{EXEMPLES}\n\n{contexte}Question : {question}\nReformulation :"
        try:
            texte = self.router.run("rewrite", prompt, system=SYSTEM).text
        except Exception:
            return question  # en cas de panne du LLM, on garde la question d'origine
        texte = texte.strip().strip('"').split("\n")[0].removeprefix("Reformulation :").strip()
        trop_long = len(texte) > max(3 * len(question), 150)
        if not texte or trop_long or any(m in texte.lower() for m in MOTS_INTERDITS):
            return question  # garde-fou : sortie incohérente du petit modèle
        return texte