"""Démonstration de l'exigence 9 : modifie un QVD comme le ferait un reload Qlik Sense.

Exemples :
    python scripts/injecter_anomalie.py --cle Allemagne --mois 2025-12 --facteur 0.85
    python scripts/injecter_anomalie.py --table nuitees --cle Agadir --facteur 0.80
    python scripts/injecter_anomalie.py --restaurer

L'API détecte la modification du fichier (en moins de 60 s), recharge les données (exigence 3)
et publie l'alerte dans le panneau de la page, sans aucune question posée.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import pandas as pd
from pyqvd import QvdTable

RACINE = Path(__file__).resolve().parents[1]
QVD = RACINE / "data" / "raw"
SAUVEGARDE = RACINE / "data" / "interim" / "qvd_originaux"
COLONNES = {"arrivees": ("marche", "arrivees"), "nuitees": ("destination", "nuitees")}


def restaurer() -> None:
    for fichier in SAUVEGARDE.glob("*.qvd"):
        shutil.copy2(fichier, QVD / fichier.name)
        print(f"Restauré : {fichier.name}")


def injecter(table: str, cle: str, mois: str, facteur: float) -> None:
    chemin = QVD / f"{table}.qvd"
    SAUVEGARDE.mkdir(parents=True, exist_ok=True)
    if not (SAUVEGARDE / chemin.name).exists():
        shutil.copy2(chemin, SAUVEGARDE / chemin.name)  # copie de l'original, une seule fois
    df = QvdTable.from_qvd(str(chemin)).to_pandas()
    colonne_cle, colonne_valeur = COLONNES[table]
    dates = pd.to_datetime(df["date"])
    masque = (df[colonne_cle] == cle) & (dates.dt.strftime("%Y-%m") == mois)
    if not masque.any():
        raise SystemExit(f"Aucune ligne pour {cle} en {mois} dans {table}.qvd")
    avant = int(df.loc[masque, colonne_valeur].sum())
    df.loc[masque, colonne_valeur] = (df.loc[masque, colonne_valeur] * facteur).round().astype(int)
    df["date"] = dates.dt.date
    QvdTable.from_pandas(df).to_qvd(str(chemin))
    apres = int(df.loc[masque, colonne_valeur].sum())
    print(f"{table}.qvd : {cle} {mois} {avant:,} -> {apres:,} (x{facteur})".replace(",", " "))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", choices=sorted(COLONNES), default="arrivees")
    parser.add_argument("--cle", default="Allemagne")
    parser.add_argument("--mois", default="2025-12")
    parser.add_argument("--facteur", type=float, default=0.85)
    parser.add_argument("--restaurer", action="store_true")
    args = parser.parse_args()
    if args.restaurer:
        restaurer()
    else:
        injecter(args.table, args.cle, args.mois, args.facteur)


if __name__ == "__main__":
    main()
