"""Outil RAG : reformulation -> recherche -> réponse fondée sur les passages, avec citations."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.rag.corpus import Chunk
from onmt_assistant.rag.rewriter import QueryRewriter

PROMPT_PATH = Path(__file__).resolve().parents[3] / "config" / "prompts" / "rag_answer.txt"
PHRASE_REFUS = "Je ne trouve pas cette information dans les sources disponibles."


class Retriever(Protocol):
    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]: ...


@dataclass
class RagResult:
    question: str
    reponse: str = ""
    sources: list[dict] = field(default_factory=list)
    contextes: list[str] = field(default_factory=list)  # passages lus (utile pour Ragas)
    etapes: list[str] = field(default_factory=list)
    refus: bool = False


def _source(chunk: Chunk) -> dict:
    src = {"document": chunk.source, "type": chunk.kind}
    src.update({k: v for k, v in chunk.meta.items() if k in {"page", "kpi", "table"}})
    return src


class RagTool:
    def __init__(self, router: ModelRouter, retriever: Retriever,
                 rewriter: QueryRewriter | None = None, k: int = 3) -> None:
        self.router = router
        self.retriever = retriever
        self.rewriter = rewriter
        self.k = k
        self.template = PROMPT_PATH.read_text(encoding="utf-8")

    def run(self, question: str, historique: list[str] | None = None,
            consigne: str = "Réponds dans la langue de la question.") -> RagResult:
        res = RagResult(question=question)
        requete = self.rewriter.rewrite(question, historique) if self.rewriter else question
        if requete != question:
            res.etapes.append(f"Question reformulée : {requete}")

        trouves = self.retriever.search(requete, self.k)
        res.etapes.append(f"{len(trouves)} passage(s) retrouvé(s) : "
                          + ", ".join(c.source for c, _ in trouves))
        if not trouves:
            res.refus, res.reponse = True, PHRASE_REFUS
            return res

        res.contextes = [c.text for c, _ in trouves]
        passages = "\n\n".join(f"[{i}] (source : {c.source})\n{c.text}"
                               for i, (c, _) in enumerate(trouves, start=1))
        reponse = self.router.run("rag", self.template.format(passages=passages,
                                                              question=question,
                                                              consigne=consigne))
        res.reponse = reponse.text.strip()
        res.etapes.append(f"Réponse rédigée par {reponse.model}")

        if PHRASE_REFUS.lower()[:30] in res.reponse.lower():
            res.refus = True
            res.etapes.append("Refus : information absente des sources")
            return res

        cites = {int(n) for n in re.findall(r"\[(\d+)\]", res.reponse)}
        utilises = [c for i, (c, _) in enumerate(trouves, start=1) if i in cites] or \
                   [c for c, _ in trouves]  # pas de citation explicite : on cite tout
        res.sources = [_source(c) for c in utilises]
        return res