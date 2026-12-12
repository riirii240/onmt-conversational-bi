"""Construit l'index vectoriel du RAG (ChromaDB) à partir des QVD, des KPI et des documents.

Usage :  python scripts/build_index.py
"""
import time
from pathlib import Path

from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.rag.corpus import build_corpus
from onmt_assistant.rag.embeddings import OllamaEmbedder
from onmt_assistant.rag.vector_store import VectorStore
from onmt_assistant.semantic.layer import SemanticLayer

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    corpus = build_corpus(SemanticLayer.load(),
                          QueryEngine.from_qvd_dir(ROOT / "data" / "raw"),
                          docs_folder=ROOT / "docs" / "corpus")
    print(f"{len(corpus)} chunks à indexer...")
    store = VectorStore(OllamaEmbedder("bge-m3"), path=ROOT / "data" / "index")
    debut = time.perf_counter()
    store.add(corpus)
    print(f"OK : {store.count()} chunks dans ChromaDB ({time.perf_counter() - debut:.1f} s)")

    for question in ["Que veut dire ICME ?",
                     "Quelles villes sont suivies ?",
                     "Quels sont les modules de Qlik Sense à l'ONMT ?",
                     "واش كاين معطيات على مراكش ؟"]:
        chunk, score = store.search(question, k=1)[0]
        print(f"\n? {question}\n  -> [{chunk.source}] score={score}\n     "
              f"{chunk.text[:110]}...")