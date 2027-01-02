"""Benchmark international du Maroc (exigence 15), à partir de données EXTERNES sourcées.

Les QVD ne contiennent que le Maroc : les autres pays viennent de config/benchmark_externe.yaml,
où chaque valeur cite sa source publique. La réponse sépare toujours données externes et QVD.
"""

from __future__ import annotations

import unicodedata

import yaml

from onmt_assistant.config import CONFIG_DIR


def _sans_accent(texte: str) -> str:
    return unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()


def charger() -> dict:
    return yaml.safe_load((CONFIG_DIR / "benchmark_externe.yaml").read_text(encoding="utf-8"))


def pays_cites(question: str) -> list[str]:
    """Pays de la table de référence cités dans la question (hors Maroc)."""
    texte = _sans_accent(question)
    return [p for p in charger()["pays"] if p != "Maroc" and _sans_accent(p) in texte]


def benchmark(pays: list[str]) -> dict:
    reference = charger()
    choisis = ["Maroc", *[p for p in pays if p in reference["pays"]]]
    maroc = reference["pays"]["Maroc"]["arrivees_millions"]
    lignes = []
    for nom in choisis:
        info = reference["pays"][nom]
        lignes.append(
            {
                "pays": nom,
                "arrivees_millions": info["arrivees_millions"],
                "croissance_pct": info["croissance_pct"],
                "ratio_vs_maroc": round(info["arrivees_millions"] / maroc, 2),
            }
        )
    lignes.sort(key=lambda ligne: -ligne["arrivees_millions"])
    rang = [ligne["pays"] for ligne in lignes].index("Maroc") + 1
    texte = [
        f"Benchmark {reference['annee']} des arrivées internationales (données externes "
        f"sourcées, hors QVD) : le Maroc est {rang}e sur {len(lignes)} pays comparés."
    ]
    for ligne in lignes:
        croissance = (
            f", {ligne['croissance_pct']:+.1f} % sur un an".replace(".", ",")
            if ligne["croissance_pct"] is not None
            else ""
        )
        texte.append(
            f"- {ligne['pays']} : {ligne['arrivees_millions']} M{croissance}".replace(".", ",", 1)
        )
    texte.append(
        "Sources : " + " ; ".join(f"{p} — {reference['pays'][p]['source']}" for p in choisis)
    )
    return {
        "annee": reference["annee"],
        "donnees": lignes,
        "graphique": {"type": "bar", "x": "pays", "y": "arrivees_millions"},
        "texte": "\n".join(texte),
    }
