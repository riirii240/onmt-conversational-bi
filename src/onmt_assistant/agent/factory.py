"""Construit l'orchestrateur complet à partir de config/settings.toml (utilisé par l'API)."""

from __future__ import annotations

from pathlib import Path

from onmt_assistant.agent.orchestrator import Orchestrator
from onmt_assistant.agent.sql_tool import SqlTool
from onmt_assistant.config import PROJECT_ROOT, load_settings
from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.llm.clients import OllamaClient
from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.rag.corpus import build_corpus
from onmt_assistant.rag.embeddings import OllamaEmbedder
from onmt_assistant.rag.glossary import Glossary
from onmt_assistant.rag.hybrid import HybridRetriever
from onmt_assistant.rag.rag_tool import RagTool
from onmt_assistant.rag.rewriter import QueryRewriter
from onmt_assistant.rag.vector_store import VectorStore
from onmt_assistant.semantic import kpis_perso
from onmt_assistant.semantic.layer import SemanticLayer


def build_orchestrator(root: Path = PROJECT_ROOT, retrieval_mode: str = "vector") -> Orchestrator:
    cfg = load_settings()["llm"]
    client = OllamaClient(
        cfg.get("base_url", "http://localhost:11434"), timeout_s=cfg.get("timeout_s", 120)
    )
    router = ModelRouter(client, cfg["light_model"], cfg["heavy_model"])

    layer = SemanticLayer.load()
    kpis_perso.appliquer(layer.kpis)  # KPI créés par les analystes via le chat (exigence 16)
    engine = QueryEngine.from_qvd_dir(root / "data" / "raw")  # lecture directe des QVD
    sql_tool = SqlTool(router, layer, Glossary(layer.kpis), engine)

    corpus = build_corpus(layer, engine, docs_folder=root / "docs" / "corpus")
    store = VectorStore(
        OllamaEmbedder(cfg.get("embedding_model", "bge-m3")), path=root / "data" / "index"
    )
    if store.count() < len(corpus):
        store.add(corpus)  # indexation automatique au premier démarrage
    rag_tool = RagTool(router, HybridRetriever(store, corpus, mode=retrieval_mode))

    return Orchestrator(router, sql_tool, rag_tool, QueryRewriter(router))
