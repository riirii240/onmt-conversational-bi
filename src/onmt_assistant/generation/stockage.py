"""Espace souverain des rapports (exigence 24) : chiffrement au repos et contrôle d'accès.

- Chaque note est chiffrée (Fernet : AES-128-CBC + HMAC-SHA256) dans data/interim/rapports/.
- Classification automatique : Public < Interne < Confidentiel < Secret.
- Un profil ne voit, ne recherche et ne peut ouvrir que les notes de son niveau d'habilitation
  ET dont les domaines de données (finance, commercial, performance) lui sont autorisés.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from cryptography.fernet import Fernet

from onmt_assistant.agent.guardrails import PROFILS
from onmt_assistant.config import PROJECT_ROOT

NIVEAUX = ["Public", "Interne", "Confidentiel", "Secret"]
HABILITATION = {"direction": 3, "finance": 2, "commercial": 1, "marketing": 1, "analyste": 0}
CHAMPS_LISTE = ("id", "titre", "classification", "audience", "cree_le", "version")


def dossier() -> Path:
    defaut = PROJECT_ROOT / "data" / "interim" / "rapports"
    chemin = Path(os.getenv("ONMT_RAPPORTS_DIR", defaut))
    chemin.mkdir(parents=True, exist_ok=True)
    return chemin


def _chiffreur() -> Fernet:
    cle = os.getenv("ONMT_CLE_RAPPORTS")
    if not cle:
        fichier = dossier() / ".cle"
        if not fichier.exists():
            fichier.write_bytes(Fernet.generate_key())
        cle = fichier.read_bytes().decode()
    return Fernet(cle.encode())


def peut_voir(profil: str, meta: dict) -> bool:
    niveau = NIVEAUX.index(meta.get("classification", "Secret"))
    domaines = set(PROFILS.get(profil, set()))
    return niveau <= HABILITATION.get(profil, -1) and set(meta.get("domaines", [])) <= domaines


def enregistrer(rapport: dict) -> None:
    contenu = json.dumps(rapport, ensure_ascii=False).encode("utf-8")
    (dossier() / f"{rapport['id']}.bin").write_bytes(_chiffreur().encrypt(contenu))


IDENTIFIANT = re.compile(r"[0-9a-f]{12}")  # format de uuid4().hex[:12] (voir report.generer)


def charger(identifiant: str) -> dict | None:
    # Liste blanche stricte : aucun chemin construit à partir d'une entrée non validée.
    if not IDENTIFIANT.fullmatch(identifiant):
        return None
    base = dossier().resolve()
    fichier = (base / f"{identifiant}.bin").resolve()
    if fichier.parent != base or not fichier.exists():
        return None
    return json.loads(_chiffreur().decrypt(fichier.read_bytes()).decode("utf-8"))


def lister(profil: str) -> list[dict]:
    """Métadonnées des seules notes que ce profil peut voir (les autres sont invisibles)."""
    metas = []
    for fichier in sorted(dossier().glob("*.bin")):
        rapport = charger(fichier.stem)
        if rapport and peut_voir(profil, rapport):
            metas.append({k: rapport[k] for k in CHAMPS_LISTE})
    return sorted(metas, key=lambda m: m["cree_le"], reverse=True)
