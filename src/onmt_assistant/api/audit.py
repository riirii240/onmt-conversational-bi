"""Journal d'audit (exigence 25) : une ligne JSON par question posée, chaînée par SHA-256.

Chaque ligne contient l'empreinte de la précédente : modifier ou supprimer une ligne casse la
chaîne, ce que détecte verifier_journal() (journal inaltérable sans base de données).
"""

from __future__ import annotations

import hashlib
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


ORIGINE = "0" * 64


def _empreinte(ligne: dict, precedent: str) -> str:
    contenu = json.dumps(ligne, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256((precedent + contenu).encode("utf-8")).hexdigest()


def _derniere_empreinte(chemin: Path) -> str:
    if not chemin.exists():
        return ORIGINE
    lignes = [x for x in chemin.read_text(encoding="utf-8").splitlines() if x.strip()]
    return json.loads(lignes[-1]).get("empreinte", ORIGINE) if lignes else ORIGINE


def verifier_journal(chemin: Path | None = None) -> dict:
    """Recalcule toute la chaîne ; indique la première ligne altérée s'il y en a une."""
    chemin = chemin or chemin_journal()
    if not chemin.exists():
        return {"valide": True, "lignes": 0, "premiere_alteration": None}
    precedent, numero = ORIGINE, 0
    for numero, brute in enumerate(chemin.read_text(encoding="utf-8").splitlines(), 1):
        ligne = json.loads(brute)
        empreinte = ligne.pop("empreinte", None)
        if ligne.get("precedent") != precedent or _empreinte(ligne, precedent) != empreinte:
            return {"valide": False, "lignes": numero, "premiere_alteration": numero}
        precedent = empreinte
    return {"valide": True, "lignes": numero, "premiere_alteration": None}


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
        "agents": resultat.get("agents", []),
        "raisonnement": resultat.get("etapes", []),
        "erreur": erreur,
    }
    chemin = chemin_journal()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with _verrou:
        ligne["precedent"] = _derniere_empreinte(chemin)
        ligne["empreinte"] = _empreinte(ligne, ligne["precedent"])
        with chemin.open("a", encoding="utf-8") as fichier:
            fichier.write(json.dumps(ligne, ensure_ascii=False) + "\n")
