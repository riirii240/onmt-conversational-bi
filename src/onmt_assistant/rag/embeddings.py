"""Modèles d'embedding : bge-m3 via Ollama (local, multilingue) et un faux modèle pour les tests."""

from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod

import httpx


class Embedder(ABC):
    """Transforme des textes en vecteurs (même interface pour tous les modèles)."""

    name: str = "embedder"

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Un vecteur par texte."""

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


class OllamaEmbedder(Embedder):
    """bge-m3 servi par Ollama : multilingue (français, arabe, anglais...), local."""

    def __init__(
        self,
        model: str = "bge-m3",
        base_url: str = "http://localhost:11434",
        batch_size: int = 16,
        timeout_s: float = 120,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.name = model
        self.batch_size = batch_size
        self.http = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport)

    def embed(self, texts: list[str]) -> list[list[float]]:
        vecteurs: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            r = self.http.post(
                "/api/embed", json={"model": self.name, "input": texts[i : i + self.batch_size]}
            )
            r.raise_for_status()
            vecteurs += r.json()["embeddings"]
        return vecteurs


class HashEmbedder(Embedder):
    """Faux modèle déterministe (sac de mots haché) : pour les tests, sans Ollama."""

    name = "hash-test"

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        vecteurs = []
        for text in texts:
            v = [0.0] * self.dim
            for mot in re.findall(r"\w+", text.lower()):
                v[int(hashlib.md5(mot.encode()).hexdigest(), 16) % self.dim] += 1.0
            norme = math.sqrt(sum(x * x for x in v)) or 1.0
            vecteurs.append([x / norme for x in v])
        return vecteurs
