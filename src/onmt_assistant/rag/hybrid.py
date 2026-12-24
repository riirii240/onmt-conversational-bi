"""Recherche hybride : BM25 (mots exacts) + vecteurs (sens), fusionnés par RRF."""

from __future__ import annotations

import re
import unicodedata

from rank_bm25 import BM25Okapi

from onmt_assistant.rag.corpus import Chunk
from onmt_assistant.rag.vector_store import VectorStore

STOPWORDS = {
    "le",
    "la",
    "les",
    "un",
    "une",
    "des",
    "de",
    "du",
    "d",
    "l",
    "et",
    "ou",
    "a",
    "au",
    "aux",
    "en",
    "dans",
    "sur",
    "pour",
    "par",
    "que",
    "qui",
    "quoi",
    "quel",
    "quelle",
    "quels",
    "quelles",
    "est",
    "sont",
    "ce",
    "cette",
    "ces",
    "il",
    "y",
    "the",
    "of",
    "what",
    "is",
}


def tokenize(text: str) -> list[str]:
    """Minuscules, sans accents, sans mots vides."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return [m for m in re.findall(r"\w+", text) if m not in STOPWORDS]


class BM25Index:
    """Recherche lexicale classique (comme un moteur de recherche web)."""

    def __init__(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        self.bm25 = BM25Okapi([tokenize(c.text) for c in chunks])

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        scores = self.bm25.get_scores(tokenize(query))
        ordre = sorted(range(len(self.chunks)), key=lambda i: scores[i], reverse=True)
        return [(self.chunks[i], float(scores[i])) for i in ordre[:k] if scores[i] > 0]


def rrf(listes: list[list[tuple[Chunk, float]]], k: int = 60) -> list[tuple[Chunk, float]]:
    """Reciprocal Rank Fusion : score = somme de 1 / (k + rang) sur chaque liste."""
    scores: dict[str, float] = {}
    chunks: dict[str, Chunk] = {}
    for liste in listes:
        for rang, (chunk, _) in enumerate(liste, start=1):
            scores[chunk.id] = scores.get(chunk.id, 0.0) + 1.0 / (k + rang)
            chunks[chunk.id] = chunk
    ordre = sorted(scores, key=scores.get, reverse=True)
    return [(chunks[i], round(scores[i], 5)) for i in ordre]


class HybridRetriever:
    """Combine la recherche vectorielle et BM25 ; mode = 'vector', 'bm25' ou 'hybrid'."""

    def __init__(
        self, store: VectorStore, chunks: list[Chunk], mode: str = "hybrid", candidates: int = 10
    ) -> None:
        if mode not in {"vector", "bm25", "hybrid"}:
            raise ValueError(f"Mode inconnu : {mode}")
        self.store = store
        self.bm25 = BM25Index(chunks)
        self.mode = mode
        self.candidates = candidates

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        if self.mode == "vector":
            return self.store.search(query, k)
        if self.mode == "bm25":
            return self.bm25.search(query, k)
        return rrf(
            [self.store.search(query, self.candidates), self.bm25.search(query, self.candidates)]
        )[:k]
