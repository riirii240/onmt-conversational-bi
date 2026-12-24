"""Couche sémantique : expose au LLM uniquement les tables, colonnes et KPI autorisés."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "config" / "semantic_layer.yaml"


@dataclass(frozen=True)
class SemanticLayer:
    """Description métier des tables et des KPI, chargée depuis le YAML."""

    tables: dict
    kpis: dict[str, dict]

    @classmethod
    def load(cls, path: str | Path | None = None) -> SemanticLayer:
        """Lit le fichier YAML de la couche sémantique."""
        path = Path(path) if path else DEFAULT_PATH
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls(tables=raw["tables"], kpis=raw.get("kpis", {}))

    def allowed_tables(self) -> set[str]:
        """Tables que le LLM a le droit d'utiliser."""
        return set(self.tables)

    def columns(self, table: str) -> list[str]:
        """Colonnes d'une table."""
        if table not in self.tables:
            raise KeyError(f"Table inconnue : {table}")
        return list(self.tables[table]["columns"])

    def schema_prompt(self) -> str:
        """Texte du schéma à envoyer au LLM."""
        lines = []
        for name, info in self.tables.items():
            lines.append(f"Table {name} : {info['description']}")
            for col, desc in info["columns"].items():
                lines.append(f"  - {col} : {desc}")
        return "\n".join(lines)

    def check_against(self, real_tables: dict[str, list[str]]) -> list[str]:
        """Compare la fiche aux vraies tables du moteur et renvoie les écarts."""
        problems = []
        for name in self.tables:
            if name not in real_tables:
                problems.append(f"table absente du moteur : {name}")
                continue
            for col in self.columns(name):
                if col not in real_tables[name]:
                    problems.append(f"colonne absente : {name}.{col}")
        return problems
