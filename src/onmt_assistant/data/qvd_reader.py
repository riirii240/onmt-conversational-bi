"""Lecture native des fichiers QVD (sans export CSV ni pipeline ETL)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from pyqvd import QvdTable


class QvdReader:
    """Charge des fichiers QVD en DataFrames pandas, en lecture seule."""

    def __init__(self, qvd_dir: str | Path) -> None:
        self.qvd_dir = Path(qvd_dir)

    def list_tables(self) -> list[str]:
        """Noms des tables disponibles (fichiers .qvd sans extension)."""
        return sorted(p.stem for p in self.qvd_dir.glob("*.qvd"))

    def read(self, name: str) -> pd.DataFrame:
        """Lit une table par son nom (avec ou sans .qvd)."""
        path = self.qvd_dir / (name if name.endswith(".qvd") else f"{name}.qvd")
        if not path.exists():
            raise FileNotFoundError(f"QVD introuvable : {path}")
        df = QvdTable.from_qvd(str(path)).to_pandas()
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"])
        return df

    def read_all(self) -> dict[str, pd.DataFrame]:
        """Lit toutes les tables du dossier."""
        return {name: self.read(name) for name in self.list_tables()}
