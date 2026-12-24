"""Interface commune des LLM (principe d'inversion des dépendances, SOLID)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class LLMResponse:
    """Réponse d'un LLM, avec les informations utiles au suivi LLMOps."""

    text: str
    model: str
    latency_s: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    meta: dict = field(default_factory=dict)


class LLMClient(ABC):
    """Contrat que doit respecter tout fournisseur de LLM."""

    @abstractmethod
    def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Envoie une conversation [{'role': ..., 'content': ...}] et renvoie la réponse."""

    def complete(self, prompt: str, system: str | None = None, **kwargs) -> LLMResponse:
        """Raccourci : un seul message utilisateur, avec un message système optionnel."""
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": prompt})
        return self.chat(messages, **kwargs)
