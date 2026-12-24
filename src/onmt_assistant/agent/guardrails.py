"""Garde-fous SQL : lecture seule, tables autorisées et cloisonnement par profil (CPS ex. 23)."""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

# Modules QVD accessibles par profil (exigence 23 : étanchéité entre modules)
PROFILS: dict[str, set[str]] = {
    "direction": {"performance", "commercial", "finance"},
    "finance": {"finance", "performance"},
    "commercial": {"commercial", "performance"},
    "marketing": {"performance", "commercial"},
    "analyste": {"performance"},
}


class UnsafeQueryError(ValueError):
    """Requête refusée par les garde-fous."""


@dataclass(frozen=True)
class CheckedQuery:
    sql: str
    tables: list[str]
    filtres: str


def tables_for_profile(profil: str, table_modules: dict[str, str]) -> set[str]:
    """Tables qu'un profil a le droit d'interroger."""
    if profil not in PROFILS:
        raise UnsafeQueryError(f"Profil inconnu : {profil}")
    modules = PROFILS[profil]
    return {t for t, m in table_modules.items() if m in modules}


def validate_sql(sql: str, allowed_tables: set[str]) -> CheckedQuery:
    """Vérifie une requête et renvoie sa version normalisée, ses tables et ses filtres."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.SqlglotError as e:
        raise UnsafeQueryError(f"SQL invalide : {e}") from e
    if len(statements) != 1:
        raise UnsafeQueryError("Une seule requête est autorisée.")
    tree = statements[0]
    if not isinstance(tree, exp.Query):
        raise UnsafeQueryError("Seules les requêtes SELECT sont autorisées (lecture seule).")
    for forbidden in (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter):
        if tree.find(forbidden):
            raise UnsafeQueryError("Opération d'écriture interdite.")

    ctes = {cte.alias_or_name for cte in tree.find_all(exp.CTE)}
    used = sorted({t.name for t in tree.find_all(exp.Table)} - ctes)
    interdites = [t for t in used if t not in allowed_tables]
    if interdites:
        raise UnsafeQueryError(f"Accès refusé aux tables : {', '.join(interdites)}")

    where = tree.find(exp.Where)
    filtres = where.this.sql(dialect="duckdb") if where else "aucun"
    return CheckedQuery(sql=tree.sql(dialect="duckdb"), tables=used, filtres=filtres)
