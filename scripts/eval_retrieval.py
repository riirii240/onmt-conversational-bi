"""Compare les stratégies de recherche du RAG sur un petit jeu de questions annotées.

Usage :  python scripts/eval_retrieval.py
"""

from pathlib import Path

from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.llm.clients import OllamaClient
from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.rag.corpus import build_corpus
from onmt_assistant.rag.embeddings import OllamaEmbedder
from onmt_assistant.rag.hybrid import HybridRetriever
from onmt_assistant.rag.rewriter import QueryRewriter
from onmt_assistant.rag.vector_store import VectorStore
from onmt_assistant.semantic.layer import SemanticLayer

ROOT = Path(__file__).resolve().parents[1]

# question -> passages acceptés ("kpi:<code>" ou nom du fichier source)
JEU_DE_TEST = [
    ("Que veut dire ICME ?", {"kpi:icme"}),
    ("Comment calcule-t-on le TCAM ?", {"kpi:tcam"}),
    ("C'est quoi la durée moyenne de séjour ?", {"kpi:dms"}),
    ("What does ATI mean?", {"kpi:ati"}),
    ("Le remplissage des hôtels", {"kpi:to", "nuitees.qvd"}),
    ("Quelles villes sont suivies ?", {"nuitees.qvd"}),
    ("شحال من ليلة دازو السياح ففاس ؟", {"nuitees.qvd", "kpi:nuitees"}),
    ("Quelles compagnies aériennes sont partenaires ?", {"partenariats_aeriens.qvd"}),
    ("Combien de touristes britanniques arrivent ?", {"arrivees.qvd"}),
    ("Budget de la promotion digitale", {"engagements.qvd", "kpi:engagements"}),
    ("Quels sont les modules de Qlik Sense à l'ONMT ?", {"contexte_onmt.md"}),
    ("Recettes en devises du tourisme", {"recettes.qvd", "kpi:trp"}),
]


def cle(chunk) -> str:
    return f"kpi:{chunk.meta['kpi']}" if chunk.kind == "kpi" else chunk.source


def evaluer(retriever, reformulees=None, k=3):
    hit1 = hitk = mrr = 0.0
    for question, attendus in JEU_DE_TEST:
        requete = reformulees[question] if reformulees else question
        cles = [cle(c) for c, _ in retriever.search(requete, k)]
        rang = next((i + 1 for i, c in enumerate(cles) if c in attendus), None)
        hit1 += rang == 1
        hitk += rang is not None
        mrr += 1 / rang if rang else 0
    n = len(JEU_DE_TEST)
    return hit1 / n, hitk / n, mrr / n


if __name__ == "__main__":
    corpus = build_corpus(
        SemanticLayer.load(),
        QueryEngine.from_qvd_dir(ROOT / "data" / "raw"),
        docs_folder=ROOT / "docs" / "corpus",
    )
    store = VectorStore(OllamaEmbedder("bge-m3"), path=ROOT / "data" / "index")
    store.add(corpus)
    rewriter = QueryRewriter(ModelRouter(OllamaClient(), "qwen2.5:3b", "qwen2.5:7b"))
    print("Reformulation des questions avec qwen2.5:3b...")
    reformulees = {q: rewriter.rewrite(q) for q, _ in JEU_DE_TEST}
    for q, r in reformulees.items():
        print(f"  {q}  ->  {r}")

    print(f"\n{len(JEU_DE_TEST)} questions annotées\n")
    print(f"{'Stratégie':<28}{'Hit@1':>8}{'Hit@3':>8}{'MRR':>8}")
    for mode in ["vector", "bm25", "hybrid"]:
        for rw in [None, reformulees]:
            nom = mode + (" + reformulation" if rw else "")
            h1, h3, mrr = evaluer(HybridRetriever(store, corpus, mode=mode), rw)
            print(f"{nom:<28}{h1:>8.0%}{h3:>8.0%}{mrr:>8.2f}")
