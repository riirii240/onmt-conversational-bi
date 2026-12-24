"""Corpus du RAG : catalogue des QVD, glossaire des KPI et documents de référence."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.semantic.layer import SemanticLayer

# Colonnes texte dont on indexe les valeurs (pour comprendre "Fès", "les Anglais"...)
CATEGORIES = {"marche", "destination", "rubrique", "compagnie", "route"}


@dataclass(frozen=True)
class Chunk:
    """Un passage indexé, avec sa provenance (pour citer la source)."""

    text: str
    source: str
    kind: str  # "catalogue" | "kpi" | "document"
    meta: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        return hashlib.sha1(f"{self.source}|{self.text}".encode()).hexdigest()[:16]


def split_text(text: str, max_chars: int = 800, overlap: int = 150) -> list[str]:
    """Découpe un texte en passages par paragraphes, avec chevauchement."""
    paragraphes = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    courant = ""
    for p in paragraphes:
        if len(courant) + len(p) + 2 <= max_chars:
            courant = f"{courant}\n\n{p}" if courant else p
            continue
        if courant:
            chunks.append(courant)
        while len(p) > max_chars:  # paragraphe trop long : découpe dure
            chunks.append(p[:max_chars])
            p = p[max_chars - overlap :]
        courant = (chunks[-1][-overlap:] + "\n\n" + p) if chunks and overlap else p
    if courant:
        chunks.append(courant)
    return chunks


def catalogue_chunks(layer: SemanticLayer, engine: QueryEngine | None = None) -> list[Chunk]:
    """Un passage par table QVD : description, colonnes et valeurs possibles."""
    chunks = []
    for table, info in layer.tables.items():
        lignes = [
            f"Table {table} (module {info['module']}, fichier {table}.qvd) : "
            f"{info['description']}."
        ]
        for col, desc in info["columns"].items():
            ligne = f"- {col} : {desc}"
            if engine and col in CATEGORIES and table in engine.list_tables():
                valeurs = engine.run(f"SELECT DISTINCT {col} FROM {table} ORDER BY 1")[col]
                ligne += f". Valeurs : {', '.join(map(str, valeurs))}"
            lignes.append(ligne)
        chunks.append(
            Chunk(
                "\n".join(lignes),
                source=f"{table}.qvd",
                kind="catalogue",
                meta={"table": table, "module": info["module"]},
            )
        )
    return chunks


def kpi_chunks(layer: SemanticLayer) -> list[Chunk]:
    """Un passage par KPI (code, nom, définition, formule, synonymes)."""
    chunks = []
    for code, k in layer.kpis.items():
        texte = (
            f"{code.upper()} - {k['nom']} : {k['definition']} "
            f"Formule : {k.get('formule', '')}. "
            f"Synonymes : {', '.join(k.get('synonymes', []))}."
        )
        chunks.append(Chunk(texte, source="semantic_layer.yaml", kind="kpi", meta={"kpi": code}))
    return chunks


def _read_pdf(path: Path) -> list[tuple[int, str]]:
    from pypdf import PdfReader  # import tardif : seulement si on a des PDF

    return [(i + 1, page.extract_text() or "") for i, page in enumerate(PdfReader(path).pages)]


def document_chunks(folder: str | Path, max_chars: int = 800, overlap: int = 150) -> list[Chunk]:
    """Documents de référence (.md, .txt, .pdf) découpés en passages, avec page."""
    chunks = []
    for path in sorted(Path(folder).glob("**/*")):
        if path.suffix.lower() in {".md", ".txt"}:
            pages = [(1, path.read_text(encoding="utf-8"))]
        elif path.suffix.lower() == ".pdf":
            pages = _read_pdf(path)
        else:
            continue
        for page, texte in pages:
            for morceau in split_text(texte, max_chars, overlap):
                chunks.append(
                    Chunk(morceau, source=path.name, kind="document", meta={"page": page})
                )
    return chunks


def build_corpus(
    layer: SemanticLayer,
    engine: QueryEngine | None = None,
    docs_folder: str | Path | None = None,
    max_chars: int = 800,
    overlap: int = 150,
) -> list[Chunk]:
    """Corpus complet du RAG."""
    corpus = catalogue_chunks(layer, engine) + kpi_chunks(layer)
    if docs_folder and Path(docs_folder).exists():
        corpus += document_chunks(docs_folder, max_chars, overlap)
    return corpus
