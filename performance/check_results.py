"""Validation automatique des résultats JMeter (TP intégrateur, partie 5).

Critères : taux d'erreur <= 1 % et temps de réponse P95 <= 500 ms.
Seuils modifiables (expérimentation « seuil JMeter trop faible ») :
    MAX_ERROR_RATE=0.01  MAX_P95_MS=500  python performance/check_results.py [results.jtl]
Code de sortie 1 si un critère n'est pas respecté : le job « performance » échoue.
"""

from __future__ import annotations

import csv
import math
import os
import sys
from pathlib import Path


def analyser(chemin: Path) -> tuple[int, float, float]:
    with chemin.open(encoding="utf-8") as fichier:
        lignes = list(csv.DictReader(fichier))
    if not lignes:
        raise ValueError("Aucun résultat JMeter")
    erreurs = sum(ligne["success"].lower() != "true" for ligne in lignes)
    durees = sorted(int(ligne["elapsed"]) for ligne in lignes)
    p95 = durees[max(0, math.ceil(0.95 * len(durees)) - 1)]
    return len(lignes), erreurs / len(lignes), p95


def main(argv: list[str]) -> int:
    chemin = Path(argv[1] if len(argv) > 1 else "results.jtl")
    max_erreurs = float(os.getenv("MAX_ERROR_RATE", "0.01"))
    max_p95 = float(os.getenv("MAX_P95_MS", "500"))
    total, taux, p95 = analyser(chemin)
    print(f"Requêtes : {total}")
    print(f"Taux d'erreur : {taux:.2%} (seuil {max_erreurs:.0%})")
    print(f"P95 : {p95} ms (seuil {max_p95:.0f} ms)")
    if taux > max_erreurs or p95 > max_p95:
        print("ÉCHEC : performances insuffisantes, déploiement bloqué")
        return 1
    print("OK : performances validées")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
