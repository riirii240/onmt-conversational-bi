"""Moteur de requêtes : exécute du SQL en lecture seule sur les tables chargées (DuckDB)."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from onmt_assistant.data.qvd_reader import QvdReader
from onmt_assistant.preprocessing.cleaning import clean_all


class QueryEngine:
    """Base DuckDB en mémoire alimentée par des DataFrames."""

    def __init__(self, tables: dict[str, pd.DataFrame], max_rows: int = 5000) -> None:
        self.max_rows = max_rows
        self.con = duckdb.connect(database=":memory:")
        self._tables = dict(tables)
        for name, df in self._tables.items():
            self.con.register(name, df)

    @classmethod
    def from_qvd_dir(cls, qvd_dir: str | Path, max_rows: int = 5000) -> QueryEngine:
        """Lit tous les QVD d'un dossier, les nettoie et les enregistre."""
        return cls(clean_all(QvdReader(qvd_dir).read_all()), max_rows=max_rows)

    def remplacer_tables(self, tables: dict[str, pd.DataFrame]) -> None:
        """Remplace les tables en mémoire sans redémarrer (après un reload Qlik Sense)."""
        for name, df in tables.items():
            self._tables[name] = df
            self.con.register(name, df)

    def recharger(self, qvd_dir: str | Path) -> None:
        """Relit les QVD du dossier (exigence 3 : synchronisation incrémentale)."""
        self.remplacer_tables(clean_all(QvdReader(qvd_dir).read_all()))

    def list_tables(self) -> list[str]:
        """Noms des tables disponibles."""
        return sorted(self._tables)

    def describe(self, table: str) -> dict[str, str]:
        """Colonnes et types d'une table, utiles pour la couche sémantique."""
        if table not in self._tables:
            raise KeyError(f"Table inconnue : {table}")
        return {c: str(t) for c, t in self._tables[table].dtypes.items()}

    def run(self, sql: str) -> pd.DataFrame:
        """Exécute une requête et renvoie au plus max_rows lignes."""
        rel = self.con.sql(sql)
        return rel.limit(self.max_rows).df()

    def export_parquet(self, out_dir: str | Path) -> list[Path]:
        """Écrit chaque table nettoyée dans data/processed au format Parquet."""
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = []
        for name in self._tables:
            path = out / f"{name}.parquet"
            self.con.sql(f"SELECT * FROM {name}").write_parquet(str(path))
            paths.append(path)
        return paths
