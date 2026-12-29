"""Implémentations de LLMClient : Ollama (local, souverain) et Mock (tests)."""

from __future__ import annotations

import time

import httpx

from onmt_assistant.llm.base import LLMClient, LLMResponse


class OllamaClient(LLMClient):
    """LLM hébergé localement avec Ollama (exigence 22 du CPS : inférence souveraine)."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        default_model: str = "qwen2.5:7b",
        timeout_s: float = 120,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.default_model = default_model
        self.http = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport)

    def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResponse:
        model = model or self.default_model
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "keep_alive": "30m",  # garde le modèle en mémoire : évite 10-20 s de rechargement
            "options": {"temperature": temperature, "num_ctx": 4096, "num_predict": 400},
        }
        if json_mode:
            payload["format"] = "json"
        start = time.perf_counter()
        r = self.http.post("/api/chat", json=payload)
        r.raise_for_status()
        data = r.json()
        return LLMResponse(
            text=data["message"]["content"],
            model=model,
            latency_s=round(time.perf_counter() - start, 3),
            tokens_in=data.get("prompt_eval_count", 0),
            tokens_out=data.get("eval_count", 0),
        )

    def is_available(self) -> bool:
        """Vrai si le serveur Ollama répond."""
        try:
            return self.http.get("/api/tags").status_code == 200
        except httpx.HTTPError:
            return False


class MockLLMClient(LLMClient):
    """Faux LLM pour les tests : renvoie des réponses prévues à l'avance, dans l'ordre."""

    def __init__(self, responses: list[str] | str = "OK") -> None:
        self.responses = [responses] if isinstance(responses, str) else list(responses)
        self.calls: list[dict] = []

    def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResponse:
        self.calls.append({"messages": messages, "model": model, "json_mode": json_mode})
        text = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        return LLMResponse(text=text, model=model or "mock")
