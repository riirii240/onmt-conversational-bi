"""KPI définis en langage naturel par un analyste (exigence 16 : modèle évolutif).

Exemple dans le chat : « Crée un indicateur China Readiness = arrivées chinoises / total × 100 ».
L'orchestrateur vérifie que la définition se calcule sur les QVD, puis l'enregistre ici : le KPI
est aussitôt connu de l'outil SQL pour tous les utilisateurs, et survit aux redémarrages.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

from onmt_assistant.config import PROJECT_ROOT

VERBES = ("crée", "cree", "créer", "creer", "définis", "definis", "définir", "definir", "ajoute")
NOMS = ("indicateur", "kpi")


def chemin() -> Path:
    defaut = PROJECT_ROOT / "data" / "interim" / "kpis_personnalises.json"
    return Path(os.getenv("ONMT_KPIS_PATH", defaut))


def code_de(nom: str) -> str:
    sans_accent = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", sans_accent.lower()).strip("_")


def detecter_definition(question: str) -> tuple[str, str] | None:
    """Renvoie (nom, formule) si la question définit un nouvel indicateur, sinon None."""
    bas = question.lower()
    if not any(verbe in bas for verbe in VERBES):
        return None
    position = next((bas.find(mot) + len(mot) for mot in NOMS if mot in bas), -1)
    if position < 0:
        return None
    reste = question[position:]
    separateur = next((s for s in ("=", ":") if s in reste), None)
    if separateur is None:
        return None
    nom, formule = reste.split(separateur, 1)
    nom, formule = nom.strip(" «»\"'"), formule.strip(" «»\"'.")
    return (nom, formule) if nom and formule else None


def charger() -> dict:
    fichier = chemin()
    return json.loads(fichier.read_text(encoding="utf-8")) if fichier.exists() else {}


def ajouter(nom: str, formule: str, auteur: str = "analyste") -> tuple[str, dict]:
    kpis = charger()
    code = code_de(nom)
    kpis[code] = {
        "nom": nom,
        "definition": f"Indicateur défini par {auteur} : {formule}",
        "formule": formule,
        "synonymes": [nom.lower()],
        "cree_le": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    fichier = chemin()
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text(json.dumps(kpis, ensure_ascii=False, indent=2), encoding="utf-8")
    return code, kpis[code]


def appliquer(kpis_couche: dict) -> dict:
    """Ajoute les KPI personnalisés à ceux de la couche sémantique (au démarrage)."""
    for code, kpi in charger().items():
        kpis_couche.setdefault(
            code, {k: kpi[k] for k in ("nom", "definition", "formule", "synonymes")}
        )
    return kpis_couche
