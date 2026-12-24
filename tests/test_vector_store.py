import json

import httpx
import pytest

from onmt_assistant.rag.corpus import Chunk
from onmt_assistant.rag.embeddings import HashEmbedder, OllamaEmbedder
from onmt_assistant.rag.vector_store import VectorStore

CHUNKS = [
    Chunk(
        "Le taux d'occupation mesure la part des chambres occupées.",
        "kpi.yaml",
        "kpi",
        {"kpi": "to"},
    ),
    Chunk(
        "Les arrivées touristiques internationales excluent les MRE.",
        "kpi.yaml",
        "kpi",
        {"kpi": "ati"},
    ),
    Chunk(
        "Le module Finance contient les engagements budgétaires.",
        "contexte.md",
        "document",
        {"page": 1},
    ),
]


@pytest.fixture
def store():
    s = VectorStore(HashEmbedder(), path=None, collection="test")
    s.add(CHUNKS)
    return s


def test_indexation_idempotente(store):
    assert store.count() == 3
    store.add(CHUNKS)  # ré-indexer ne crée pas de doublons
    assert store.count() == 3


def test_recherche_trouve_le_bon_passage(store):
    chunk, score = store.search("taux d'occupation des chambres", k=1)[0]
    assert chunk.meta == {"kpi": "to"}
    assert 0 < score <= 1


def test_recherche_garde_la_source(store):
    chunk, _ = store.search("budget engagements finance", k=1)[0]
    assert chunk.source == "contexte.md" and chunk.meta["page"] == 1


def test_persistance_sur_disque(tmp_path):
    VectorStore(HashEmbedder(), path=tmp_path).add(CHUNKS)
    assert VectorStore(HashEmbedder(), path=tmp_path).count() == 3


def test_ollama_embedder_par_lots():
    appels = []

    def fake(request):
        body = json.loads(request.content)
        appels.append(len(body["input"]))
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2]] * len(body["input"])})

    emb = OllamaEmbedder(batch_size=2, transport=httpx.MockTransport(fake))
    assert len(emb.embed(["a", "b", "c"])) == 3
    assert appels == [2, 1]
