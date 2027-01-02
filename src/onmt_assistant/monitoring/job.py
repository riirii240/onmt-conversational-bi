"""Agent de surveillance : analyse les QVD et publie les alertes (commande onmt-monitoring).

Il tourne tout seul dans l'API (toutes les 60 s et à chaque modification d'un QVD), ou à la
demande : `python scripts/run_monitoring.py`. Les alertes sont écrites dans
data/interim/alertes.json, lu par l'endpoint /alertes et le panneau d'alertes de la page.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path

from onmt_assistant.config import PROJECT_ROOT, load_settings
from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.models.anomaly import load_series
from onmt_assistant.monitoring.anomaly import detecter_alertes
from onmt_assistant.monitoring.collaboration import consolider, filtrer_pour


def reglages() -> dict:
    return load_settings().get("monitoring", {})


def dossier_qvd() -> Path:
    return PROJECT_ROOT / load_settings().get("data", {}).get("qvd_dir", "data/raw")


def chemin_alertes() -> Path:
    defaut = PROJECT_ROOT / "data" / "interim" / "alertes.json"
    return Path(os.getenv("ONMT_ALERTES_PATH", defaut))


def signature_qvd(dossier: Path) -> tuple:
    """Empreinte des QVD (nom, date de modification, taille) : change à chaque reload Qlik."""
    return tuple(
        (p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in sorted(dossier.glob("*.qvd"))
    )


def executer(engine: QueryEngine | None = None, seuil: float | None = None) -> dict:
    """Analyse toutes les séries et écrit le rapport d'alertes. Renvoie ce rapport."""
    engine = engine or QueryEngine.from_qvd_dir(dossier_qvd(), max_rows=100_000)
    seuil = float(seuil if seuil is not None else reglages().get("seuil_ecart", 0.15))
    alertes = [consolider(a, engine) for a in detecter_alertes(load_series(engine), seuil=seuil)]
    rapport = {
        "analyse_le": datetime.now(UTC).isoformat(timespec="seconds"),
        "seuil": seuil,
        "nb_alertes": len(alertes),
        "alertes": alertes,
    }
    chemin = chemin_alertes()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    return rapport


def lire_alertes(profil: str | None = None) -> dict:
    chemin = chemin_alertes()
    if not chemin.exists():
        return {"analyse_le": None, "seuil": None, "nb_alertes": 0, "alertes": []}
    rapport = json.loads(chemin.read_text(encoding="utf-8"))
    if profil is not None:
        rapport["alertes"] = [filtrer_pour(a, profil) for a in rapport["alertes"]]
    return rapport


def main() -> None:
    rapport = executer()
    print(f"{rapport['nb_alertes']} alerte(s) — seuil {rapport['seuil']:.0%}")
    for alerte in rapport["alertes"]:
        print(f"  [{alerte['gravite']}] {alerte['agent']} : {alerte['message']}")
