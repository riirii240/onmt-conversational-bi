"""Lit le fichier de résultats JMeter (.jtl) et vérifie les seuils du TP.

Usage : python perf/check_results.py perf/results.jtl [--max-erreurs 1.0] [--p95 500]
Code de sortie : 0 si les seuils sont respectés, 1 sinon (la CI s'en sert).
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import defaultdict


def percentile(valeurs: list[float], p: float) -> float:
    """Percentile par rang le plus proche (p entre 0 et 100)."""
    triees = sorted(valeurs)
    rang = max(1, math.ceil(p / 100 * len(triees)))
    return triees[rang - 1]


def lire(chemin: str) -> list[dict]:
    with open(chemin, newline="", encoding="utf-8") as fichier:
        return list(csv.DictReader(fichier))


def resume(lignes: list[dict]) -> dict:
    durees = [float(ligne["elapsed"]) for ligne in lignes]
    erreurs = sum(1 for ligne in lignes if ligne["success"].strip().lower() != "true")
    return {
        "requetes": len(lignes),
        "erreurs_pct": 100 * erreurs / len(lignes),
        "moyenne_ms": sum(durees) / len(durees),
        "p95_ms": percentile(durees, 95),
        "max_ms": max(durees),
    }


def main() -> int:
    parseur = argparse.ArgumentParser(description=__doc__)
    parseur.add_argument("fichier", help="fichier .jtl produit par JMeter")
    parseur.add_argument("--max-erreurs", type=float, default=1.0, help="taux d'erreurs max, en %%")
    parseur.add_argument("--p95", type=float, default=500.0, help="P95 maximal, en ms")
    args = parseur.parse_args()

    lignes = lire(args.fichier)
    if not lignes:
        print("ÉCHEC : le fichier de résultats est vide.")
        return 1

    par_requete = defaultdict(list)
    for ligne in lignes:
        par_requete[ligne["label"]].append(ligne)

    for nom, groupe in sorted(par_requete.items()):
        r = resume(groupe)
        print(
            f"{nom:<12} {r['requetes']:>6} req | erreurs {r['erreurs_pct']:5.2f} % | "
            f"moy {r['moyenne_ms']:7.1f} ms | P95 {r['p95_ms']:7.1f} ms | "
            f"max {r['max_ms']:7.1f} ms"
        )

    total = resume(lignes)
    print("-" * 78)
    print(
        f"{'TOTAL':<12} {total['requetes']:>6} req | erreurs {total['erreurs_pct']:5.2f} % | "
        f"moy {total['moyenne_ms']:7.1f} ms | P95 {total['p95_ms']:7.1f} ms"
    )

    ok_erreurs = total["erreurs_pct"] <= args.max_erreurs
    ok_p95 = total["p95_ms"] <= args.p95
    print(f"Erreurs <= {args.max_erreurs} % : {'OK' if ok_erreurs else 'ÉCHEC'}")
    print(f"P95 <= {args.p95:.0f} ms : {'OK' if ok_p95 else 'ÉCHEC'}")
    return 0 if ok_erreurs and ok_p95 else 1


if __name__ == "__main__":
    sys.exit(main())
