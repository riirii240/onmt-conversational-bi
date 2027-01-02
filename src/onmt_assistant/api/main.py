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
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from prometheus_fastapi_instrumentator import Instrumentator

from onmt_assistant.agent import mock
from onmt_assistant.api import metriques
from onmt_assistant.api.audit import journaliser, verifier_journal
from onmt_assistant.api.schemas import (
    ChatRequest,
    ChatResponse,
    ModificationRapport,
    SourceCsv,
)
from onmt_assistant.data.croisement import verifier_csv
from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.generation import report, stockage
from onmt_assistant.monitoring import job as surveillance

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


def publier_metriques_alertes(rapport: dict) -> None:
    for niveau in ("critique", "élevée", "modérée"):
        nombre = sum(a["gravite"] == niveau for a in rapport.get("alertes", []))
        metriques.ALERTES.labels(gravite=niveau).set(nombre)


def verifier_donnees(signature_precedente: tuple | None) -> tuple:
    """Un cycle de surveillance : si un QVD a changé (reload Qlik), on recharge les données de
    l'assistant (exigence 3) puis on relance la détection d'anomalies (exigence 9)."""
    dossier = surveillance.dossier_qvd()
    signature = surveillance.signature_qvd(dossier)
    if not signature or signature == signature_precedente:
        return signature_precedente or signature
    _moteur_mock.cache_clear()
    if signature_precedente is not None and _orchestrateur.cache_info().currsize:
        orch = _orchestrateur()
        orch.sql_tool.engine.recharger(dossier)
        orch._cache.clear()  # les réponses en cache portaient sur les anciennes données
        logger.info("QVD modifiés : données de l'assistant rechargées")
    publier_metriques_alertes(surveillance.executer())
    return signature


def _surveiller() -> None:
    """Agent proactif : tourne en continu, sans aucune requête humaine (mode PUSH)."""
    signature = None
    intervalle = float(surveillance.reglages().get("intervalle_s", 60))
    while True:
        try:
            signature = verifier_donnees(signature)
        except Exception:  # noqa: BLE001 - la surveillance ne doit jamais arrêter l'API
            logger.exception("Cycle de surveillance en échec")
        time.sleep(intervalle)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not mode_mock():
        threading.Thread(target=_prechauffer, daemon=True).start()
    if surveillance.signature_qvd(surveillance.dossier_qvd()):  # QVD présents (pas sur Azure)
        threading.Thread(target=_surveiller, daemon=True).start()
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


@lru_cache(maxsize=1)
def _moteur_mock() -> QueryEngine:
    return QueryEngine.from_qvd_dir(surveillance.dossier_qvd(), max_rows=100_000)


def moteur() -> QueryEngine:
    """Moteur de données : celui de l'orchestrateur, ou les QVD seuls en mode mock."""
    if not surveillance.signature_qvd(surveillance.dossier_qvd()):
        raise HTTPException(status_code=503, detail="Aucun fichier QVD disponible.")
    return _moteur_mock() if mode_mock() else _orchestrateur().sql_tool.engine


def routeur():
    return None if mode_mock() else _orchestrateur().router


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
        reponse = ChatResponse(**contenu)
        metriques.enregistrer(contenu, time.perf_counter() - debut)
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


@app.get("/kpis")
def kpis(profil: str = "direction", annee: int | None = None) -> dict:
    """Bandeau de KPI de la page d'accueil (tables du module Performance, visibles par tous)."""
    from onmt_assistant.generation.cockpit import cockpit

    nb = len(surveillance.lire_alertes(profil).get("alertes", []))
    return cockpit(moteur(), nb_alertes=nb, annee=annee)


@app.get("/alertes")
def alertes(profil: str = "direction") -> dict:
    """Alertes proactives publiées par les agents, filtrées selon le profil (exigences 8, 9, 23)."""
    return surveillance.lire_alertes(profil)


@app.post("/alertes/analyser")
def analyser_maintenant(profil: str = "direction") -> dict:
    """Relance immédiatement la détection (démonstration)."""
    if not surveillance.signature_qvd(surveillance.dossier_qvd()):
        raise HTTPException(status_code=404, detail="Aucun fichier QVD à surveiller.")
    publier_metriques_alertes(surveillance.executer())
    return surveillance.lire_alertes(profil)  # filtré : jamais de constat hors périmètre


@app.get("/audit/verification")
def verification_audit() -> dict:
    """Vérifie que le journal d'audit n'a pas été modifié (chaîne d'empreintes SHA-256)."""
    return verifier_journal()


@app.get("/rapports")
def liste_rapports(profil: str = "direction") -> list[dict]:
    """Notes visibles par ce profil uniquement (exigence 24 : ni vues, ni recherchables sinon)."""
    return stockage.lister(profil)


def _rapport_autorise(identifiant: str, profil: str) -> dict:
    rapport = stockage.charger(identifiant)
    if rapport is None:
        raise HTTPException(status_code=404, detail="Note introuvable.")
    if not stockage.peut_voir(profil, rapport):
        raise HTTPException(status_code=403, detail="Accès refusé pour ce profil.")
    return rapport


@app.get("/rapports/{identifiant}", response_class=HTMLResponse)
def ouvrir_rapport(identifiant: str, profil: str = "direction") -> str:
    return report.rendre_html(_rapport_autorise(identifiant, profil))


@app.get("/rapports/{identifiant}/email")
def email_rapport(identifiant: str, profil: str = "direction") -> Response:
    """E-mail (.eml) prêt à envoyer avec la note jointe (exigence 10)."""
    rapport = _rapport_autorise(identifiant, profil)
    entete = {"Content-Disposition": f'attachment; filename="note_{identifiant}.eml"'}
    return Response(report.courriel(rapport), media_type="message/rfc822", headers=entete)


@app.post("/rapports/{identifiant}/modifier")
def modifier_rapport(identifiant: str, demande: ModificationRapport) -> dict:
    """Itération conversationnelle sur une note, sans la régénérer (exigence 20)."""
    rapport = _rapport_autorise(identifiant, demande.profil)
    changement = report.modifier(rapport, demande.instruction, moteur(), demande.profil, routeur())
    return {"changement": changement, "version": rapport["version"]}


@app.post("/sources/csv")
def injecter_csv(source: SourceCsv) -> dict:
    """Vérification croisée d'une source CSV avec les QVD (exigence 11)."""
    try:
        return verifier_csv(source.contenu, moteur())
    except (ValueError, KeyError) as erreur:
        raise HTTPException(status_code=422, detail=str(erreur)) from erreur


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
