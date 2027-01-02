"""Formats d'entrée et de sortie de l'API (le contrat entre l'agent et la page web)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    utilisateur: str = "anonyme"
    profil: str = "direction"
    historique: list[dict] | None = None
    stream: bool = True


class Source(BaseModel):
    """Source SQL (qvd + filtres) ou source documentaire du RAG (document, type, page, kpi)."""

    model_config = ConfigDict(extra="allow")

    qvd: str | None = None
    filtres: str | None = None
    document: str | None = None


class ChatResponse(BaseModel):
    reponse: str
    langue: str
    agents: list[str]
    etapes: list[str]
    sql: str | None = None
    sources: list[Source] = []
    donnees: list[dict] = []
    graphique: dict | None = None
    refus: bool = False
    lien: dict | None = None  # note stratégique générée (exigence 17)


class ModificationRapport(BaseModel):
    profil: str = "direction"
    instruction: str = Field(min_length=3, max_length=500)


class SourceCsv(BaseModel):
    contenu: str = Field(min_length=10, max_length=2_000_000)
