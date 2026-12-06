"""Préparation des données : nettoyage, typage et normalisation des tables QVD."""
from __future__ import annotations

import unicodedata

import pandas as pd

# Variantes d'écriture ramenées à un nom unique (accents, casse, anglais...)
ALIASES = {
    "fes": "Fes", "fez": "Fes",
    "tetouan": "Tetouan",
    "marrakesh": "Marrakech",
    "royaume uni": "Royaume-Uni", "uk": "Royaume-Uni",
    "etats unis": "Etats-Unis", "usa": "Etats-Unis",
    "pays bas": "Pays-Bas",
}

KEY_COLUMNS = {"date", "marche", "destination", "rubrique", "compagnie", "route"}


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c))


def normalize_label(value: object) -> object:
    """Nettoie un libellé : espaces, accents, variantes connues."""
    if not isinstance(value, str):
        return value
    cleaned = " ".join(value.split())
    key = _strip_accents(cleaned).lower().replace("-", " ")
    return ALIASES.get(key, cleaned)


def clean_table(df: pd.DataFrame) -> pd.DataFrame:
    """Renvoie une copie nettoyée de la table.

    - noms de colonnes en minuscules sans espaces ;
    - colonne date convertie en datetime (1er jour du mois) ;
    - libellés texte normalisés ;
    - lignes sans clé supprimées, doublons supprimés ;
    - valeurs numériques négatives remplacées par NA (impossibles en tourisme).
    """
    out = df.copy()
    out.columns = [str(c).strip().lower().replace(" ", "_") for c in out.columns]

    if "date" in out.columns:
        dates = pd.to_datetime(out["date"], errors="coerce")
        out["date"] = dates.dt.to_period("M").dt.to_timestamp()

    for col in out.select_dtypes(include=["object", "string"]).columns:
        out[col] = out[col].map(normalize_label)

    keys = [c for c in out.columns if c in KEY_COLUMNS]
    out = out.dropna(subset=keys).drop_duplicates(subset=keys or None, keep="last")

    for col in out.select_dtypes(include="number").columns:
        is_int = pd.api.types.is_integer_dtype(out[col])
        out[col] = out[col].mask(out[col] < 0)
        if is_int:
            out[col] = out[col].astype("Int64")

    return out.reset_index(drop=True)


def clean_all(tables: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Nettoie toutes les tables d'un dictionnaire {nom: DataFrame}."""
    return {name: clean_table(df) for name, df in tables.items()}