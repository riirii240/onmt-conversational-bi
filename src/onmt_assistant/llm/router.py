"""Stratégie multi-modèles du CPS : modèle léger pour les tâches simples, lourd sinon."""
from __future__ import annotations

from onmt_assistant.llm.base import LLMClient, LLMResponse

# Tâches confiées au modèle léger (rapides, peu de raisonnement)
LIGHT_TASKS = {"routing", "language", "rewrite", "classification"}


class ModelRouter:
    """Choisit automatiquement le modèle selon la tâche."""

    def __init__(self, client: LLMClient, light_model: str, heavy_model: str) -> None:
        self.client = client
        self.light_model = light_model
        self.heavy_model = heavy_model

    def model_for(self, task: str) -> str:
        return self.light_model if task in LIGHT_TASKS else self.heavy_model

    def run(self, task: str, prompt: str, system: str | None = None,
            json_mode: bool = False) -> LLMResponse:
        return self.client.complete(prompt, system=system,
                                    model=self.model_for(task), json_mode=json_mode)