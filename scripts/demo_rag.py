"""Démo de l'outil RAG avec le vrai LLM local et l'index ChromaDB.

Usage :  python scripts/demo_rag.py   (lancer d'abord scripts/build_index.py)
"""

from pathlib import Path

from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.llm.clients import OllamaClient
from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.rag.corpus import build_corpus
from onmt_assistant.rag.embeddings import OllamaEmbedder
from onmt_assistant.rag.hybrid import HybridRetriever
from onmt_assistant.rag.rag_tool import RagTool
from onmt_assistant.rag.rewriter import QueryRewriter
from onmt_assistant.rag.vector_store import VectorStore
from onmt_assistant.semantic.layer import SemanticLayer

ROOT = Path(__file__).resolve().parents[1]

QUESTIONS = [
    "Que veut dire ICME et comment le calcule-t-on ?",
    "Quels sont les modules de la plateforme Qlik Sense de l'ONMT ?",
    "شنو هو معدل مدة الإقامة ؟",
    "Quel est le meilleur restaurant de Marrakech ?",
]

if __name__ == "__main__":
    corpus = build_corpus(
        SemanticLayer.load(),
        QueryEngine.from_qvd_dir(ROOT / "data" / "raw"),
        docs_folder=ROOT / "docs" / "corpus",
    )
    store = VectorStore(OllamaEmbedder("bge-m3"), path=ROOT / "data" / "index")
    router = ModelRouter(OllamaClient(), light_model="qwen2.5:3b", heavy_model="qwen2.5:7b")
    tool = RagTool(router, HybridRetriever(store, corpus, mode="vector"), QueryRewriter(router))
    for question in QUESTIONS:
        print("=" * 70, f"\n? {question}")
        res = tool.run(question)
        for etape in res.etapes:
            print("  -", etape)
        print(f"\n  {'REFUS' if res.refus else 'RÉPONSE'} : {res.reponse}")
        print("  Sources :", res.sources)
