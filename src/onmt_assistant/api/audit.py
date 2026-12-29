"""Journal d'audit (exigence 25) : une ligne JSON par question posée."""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path

from onmt_assistant.config import PROJECT_ROOT

_verrou = threading.Lock()


def chemin_journal() -> Path:
    """data/interim/ est ignoré par Git : le journal n'est jamais poussé."""
    defaut = PROJECT_ROOT / "data" / "interim" / "audit.jsonl"
    return Path(os.getenv("ONMT_AUDIT_PATH", defaut))


def journaliser(
    utilisateur: str,
    profil: str,
    question: str,
    resultat: dict | None = None,
    erreur: str | None = None,
) -> None:
    resultat = resultat or {}
    ligne = {
        "horodatage": datetime.now(UTC).isoformat(timespec="seconds"),
        "utilisateur": utilisateur,
        "profil": profil,
        "question": question,
        "qvd": [s["qvd"] for s in resultat.get("sources", []) if s.get("qvd")],
        "documents": [s["document"] for s in resultat.get("sources", []) if s.get("document")],
        "sql": resultat.get("sql"),
        "refus": resultat.get("refus"),
        "erreur": erreur,
    }
    chemin = chemin_journal()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with _verrou, chemin.open("a", encoding="utf-8") as fichier:
        fichier.write(json.dumps(ligne, ensure_ascii=False) + "\n")
