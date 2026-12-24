"""Service d'inférence temps réel (FastAPI)."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

# Le 20 décembre : remplacer cette ligne par le vrai agent.
from onmt_assistant.agent.mock import ask
from onmt_assistant.api.audit import journaliser
from onmt_assistant.api.schemas import ChatRequest, ChatResponse

logger = logging.getLogger(__name__)
app = FastAPI(title="ONMT Assistant", version="0.1.0")


def evenement(nom: str, contenu: object) -> str:
    """Un message au format Server-Sent Events."""
    return f"event: {nom}\ndata: {json.dumps(contenu, ensure_ascii=False)}\n\n"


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


# "def" et non "async def" : ask() est bloquant, FastAPI l'exécute dans un thread.
@app.post("/chat", response_model=None)
def chat(requete: ChatRequest) -> ChatResponse | StreamingResponse:
    try:
        resultat = ask(requete.question, requete.profil, requete.historique)
        reponse = ChatResponse(**resultat)
    except Exception as exc:
        logger.exception("Échec de l'agent")
        journaliser(requete.utilisateur, requete.profil, requete.question, erreur=repr(exc))
        raise HTTPException(status_code=500, detail="L'assistant a rencontré une erreur.") from exc

    journaliser(requete.utilisateur, requete.profil, requete.question, reponse.model_dump())
    if not requete.stream:
        return reponse
    return StreamingResponse(diffuser(reponse), media_type="text/event-stream")
