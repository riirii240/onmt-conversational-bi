"""Service d'inférence temps réel (FastAPI)."""

from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
from collections.abc import Iterator
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from prometheus_fastapi_instrumentator import Instrumentator

from onmt_assistant.agent import mock
from onmt_assistant.api import metriques
from onmt_assistant.api.audit import journaliser
from onmt_assistant.api.schemas import ChatRequest, ChatResponse

logger = logging.getLogger(__name__)


def mode_mock() -> bool:
    return os.getenv("ONMT_AGENT", "orchestrator") == "mock"


def _prechauffer() -> None:
    """Charge l'orchestrateur et les modèles Ollama dès le démarrage, en arrière-plan."""
    try:
        orch = _orchestrateur()
        for modele in {orch.router.light_model, orch.router.heavy_model}:
            orch.router.client.http.post(
                "/api/generate", json={"model": modele, "keep_alive": "30m"}
            )
        logger.info("Orchestrateur et modèles prêts")
    except Exception:  # noqa: BLE001 - le premier appel réessaiera
        logger.exception("Préchauffage impossible")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not mode_mock():
        threading.Thread(target=_prechauffer, daemon=True).start()
    yield


app = FastAPI(title="ONMT Assistant", version="0.1.0", lifespan=lifespan)
# /metrics : requêtes HTTP, statuts, latences (P95) + métriques métier de metriques.py
Instrumentator(excluded_handlers=["/metrics", "/static.*"]).instrument(app).expose(
    app, include_in_schema=False
)

STATIC = Path(__file__).resolve().parents[1] / "web" / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@lru_cache(maxsize=1)
def _orchestrateur():
    """Construit l'orchestrateur une seule fois (QVD, index RAG, modèles Ollama)."""
    from onmt_assistant.agent.factory import build_orchestrator

    return build_orchestrator()


def ask(
    question: str,
    profil: str = "direction",
    historique: list[dict] | None = None,
    on_etape=None,
) -> dict:
    """Vrai orchestrateur multi-agents, ou agent mock si ONMT_AGENT=mock (CI, Azure sans GPU)."""
    if mode_mock():
        return mock.ask(question, profil, historique)
    return _orchestrateur().ask(question, profil=profil, historique=historique, on_etape=on_etape)


def evenement(nom: str, contenu: object) -> str:
    """Un message au format Server-Sent Events."""
    return f"event: {nom}\ndata: {json.dumps(contenu, ensure_ascii=False)}\n\n"


def diffuser_en_direct(requete: ChatRequest) -> Iterator[str]:
    """Streaming réel : chaque étape est envoyée dès qu'elle est faite, puis la réponse."""
    file: queue.Queue = queue.Queue()

    def travail() -> None:
        try:
            resultat = ask(
                requete.question,
                requete.profil,
                requete.historique,
                on_etape=lambda etape: file.put(("etape", etape)),
            )
            file.put(("fin", resultat))
        except Exception as exc:  # noqa: BLE001 - transmis à la page et au journal
            file.put(("erreur", exc))

    debut = time.perf_counter()
    threading.Thread(target=travail, daemon=True).start()
    envoyees = 0
    while True:
        genre, contenu = file.get()
        if genre == "etape":
            envoyees += 1
            yield evenement("etape", contenu)
            continue
        if genre == "erreur":
            logger.error("Échec de l'agent : %r", contenu)
            metriques.enregistrer(None, time.perf_counter() - debut)
            journaliser(requete.utilisateur, requete.profil, requete.question, erreur=repr(contenu))
            yield evenement("erreur", "L'assistant a rencontré une erreur.")
            return
        metriques.enregistrer(contenu, time.perf_counter() - debut)
        reponse = ChatResponse(**contenu)
        journaliser(requete.utilisateur, requete.profil, requete.question, reponse.model_dump())
        for etape in reponse.etapes[envoyees:]:  # agent mock : étapes non diffusées en direct
            yield evenement("etape", etape)
        for mot in reponse.reponse.split(" "):
            yield evenement("token", mot + " ")
        yield evenement("fin", reponse.model_dump())
        return


def diffuser(reponse: ChatResponse) -> Iterator[str]:
    """Envoie les étapes, puis le texte mot par mot, puis la réponse complète."""
    for etape in reponse.etapes:
        yield evenement("etape", etape)
    for mot in reponse.reponse.split(" "):
        yield evenement("token", mot + " ")
    yield evenement("fin", reponse.model_dump())


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": app.version}


@app.get("/", include_in_schema=False)
def accueil() -> FileResponse:
    return FileResponse(STATIC / "index.html")


# "def" et non "async def" : ask() est bloquant, FastAPI l'exécute dans un thread.
@app.post("/chat", response_model=None)
def chat(requete: ChatRequest) -> ChatResponse | StreamingResponse:
    if requete.stream:
        return StreamingResponse(diffuser_en_direct(requete), media_type="text/event-stream")
    debut = time.perf_counter()
    try:
        resultat = ask(requete.question, requete.profil, requete.historique)
        reponse = ChatResponse(**resultat)
    except Exception as exc:
        logger.exception("Échec de l'agent")
        metriques.enregistrer(None, time.perf_counter() - debut)
        journaliser(requete.utilisateur, requete.profil, requete.question, erreur=repr(exc))
        raise HTTPException(status_code=500, detail="L'assistant a rencontré une erreur.") from exc

    metriques.enregistrer(resultat, time.perf_counter() - debut)
    journaliser(requete.utilisateur, requete.profil, requete.question, reponse.model_dump())
    return reponse
