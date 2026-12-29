"""Métriques Prometheus : mesure de chaque requête et page /metrics."""
from __future__ import annotations

import time

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

REQUETES = Counter(
    "onmt_http_requests_total",
    "Nombre de requêtes HTTP reçues",
    ["methode", "chemin", "statut"],
)

DUREE = Histogram(
    "onmt_http_request_duration_seconds",
    "Durée de traitement des requêtes HTTP, en secondes",
    ["chemin"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)

EN_COURS = Gauge(
    "onmt_http_requests_in_progress",
    "Nombre de requêtes en cours de traitement",
)


def installer(app: FastAPI) -> None:
    """Branche la mesure des requêtes et la route GET /metrics sur l'application."""

    @app.middleware("http")
    async def mesurer(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)

        debut = time.perf_counter()
        statut = 500
        EN_COURS.inc()
        try:
            reponse = await call_next(request)
            statut = reponse.status_code
            return reponse
        finally:
            EN_COURS.dec()
            route = request.scope.get("route")
            chemin = route.path if route else "inconnu"
            DUREE.labels(chemin).observe(time.perf_counter() - debut)
            REQUETES.labels(request.method, chemin, str(statut)).inc()

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)