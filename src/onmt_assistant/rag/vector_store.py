"""Base vectorielle ChromaDB (couche 4 du CPS) : indexation et recherche par similarité."""
from __future__ import annotations

import json
from pathlib import Path

import chromadb

from onmt_assistant.rag.corpus import Chunk
from onmt_assistant.rag.embeddings import Embedder


class VectorStore:
    """Collection ChromaDB persistante sur disque (ou en mémoire si path=None)."""

    def __init__(self, embedder: Embedder, path: str | Path | None = None,
                 collection: str = "onmt") -> None:
        self.embedder = embedder
        client = (chromadb.PersistentClient(path=str(path)) if path
                  else chromadb.EphemeralClient())
        self.collection = client.get_or_create_collection(
            name=f"{collection}_{embedder.name.replace(':', '_')}",
            metadata={"hnsw:space": "cosine"},
        )

    def add(self, chunks: list[Chunk]) -> int:
        """Indexe (ou met à jour) des chunks ; renvoie le nombre de chunks indexés."""
        if not chunks:
            return 0
        self.collection.upsert(
            ids=[c.id for c in chunks],
            documents=[c.text for c in chunks],
            embeddings=self.embedder.embed([c.text for c in chunks]),
            metadatas=[{"source": c.source, "kind": c.kind, "meta": json.dumps(c.meta)}
                       for c in chunks],
        )
        return len(chunks)

    def count(self) -> int:
        return self.collection.count()

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        """Les k chunks les plus proches de la question, avec leur score (1 = identique)."""
        if self.count() == 0:
            return []
        res = self.collection.query(query_embeddings=[self.embedder.embed_one(query)],
                                    n_results=min(k, self.count()))
        resultats = []
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0],
                                   res["distances"][0], strict=True):
            chunk = Chunk(doc, source=meta["source"], kind=meta["kind"],
                          meta=json.loads(meta["meta"]))
            resultats.append((chunk, round(1 - dist, 4)))
        return resultats