"""Glossaire des KPI : retrouve les définitions utiles pour une question (recherche lexicale)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", _normalize(text)))


@dataclass(frozen=True)
class KpiEntry:
    code: str
    nom: str
    definition: str
    formule: str = ""
    synonymes: tuple[str, ...] = ()

    def texte(self) -> str:
        ligne = f"- {self.code.upper()} ({self.nom}) : {self.definition}"
        return ligne + (f" Formule : {self.formule}" if self.formule else "")


class Glossary:
    """Recherche les KPI pertinents pour une question (acronymes, noms, synonymes)."""

    def __init__(self, kpis: dict) -> None:
        self.entries = [
            KpiEntry(
                code=code,
                nom=info.get("nom", code),
                definition=info.get("definition", ""),
                formule=info.get("formule", ""),
                synonymes=tuple(info.get("synonymes", [])),
            )
            for code, info in kpis.items()
        ]

    def _score(self, entry: KpiEntry, question: str) -> int:
        q_norm = _normalize(question)
        q_words = _words(question)
        score = 0
        if entry.code.lower() in q_words:
            score += 10  # acronyme exact (ATI, TCAM...)
        for expr in (entry.nom, *entry.synonymes):
            if _normalize(expr) in q_norm:
                score += 5  # nom complet ou synonyme présent
        score += len(q_words & _words(entry.nom))  # mots en commun
        return score

    def search(self, question: str, k: int = 3) -> list[KpiEntry]:
        """Les k KPI les plus pertinents pour la question."""
        scored = [(self._score(e, question), e) for e in self.entries]
        scored = [s for s in scored if s[0] > 0]
        scored.sort(key=lambda s: s[0], reverse=True)
        return [e for _, e in scored[:k]]

    def context_for(self, question: str, k: int = 3) -> str:
        """Texte des définitions à injecter dans le prompt du LLM."""
        found = self.search(question, k)
        return "\n".join(e.texte() for e in found) if found else "Aucun KPI spécifique."
