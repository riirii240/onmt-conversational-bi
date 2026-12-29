"""Outil Text-to-SQL : le LLM écrit la requête, les garde-fous la vérifient, le moteur calcule."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from onmt_assistant.agent.guardrails import UnsafeQueryError, tables_for_profile, validate_sql
from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.rag.glossary import Glossary
from onmt_assistant.semantic.layer import SemanticLayer

PROMPT_PATH = Path(__file__).resolve().parents[3] / "config" / "prompts" / "text_to_sql.txt"
MAX_ESSAIS = 2  # 1 essai + 1 auto-correction


@dataclass
class SqlResult:
    """Résultat de l'outil SQL (champs repris dans la réponse finale du chatbot)."""

    question: str
    sql: str = ""
    donnees: list[dict] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    etapes: list[str] = field(default_factory=list)
    refus: bool = False
    raison: str = ""


def extract_sql(text: str) -> str:
    """Récupère le SQL dans la réponse du LLM (enlève ```sql ... ``` et le texte autour)."""
    bloc = re.search(r"```(?:sql)?\s*(.*?)```", text, flags=re.S | re.I)
    sql = bloc.group(1) if bloc else text
    return sql.strip().rstrip(";").strip()


MOTS_TABLE = {
    "arrivees": (
        "arriv",
        "touriste",
        "marché",
        "marche",
        "pays",
        "mre",
        "émetteur",
        "emetteur",
        "france",
        "espagne",
        "allemagne",
        "royaume",
        "italie",
        "ati",
        "visiteur",
    ),
    "nuitees": (
        "nuit",
        "occupation",
        "hôtel",
        "hotel",
        "hébergement",
        "destination",
        "ville",
        "marrakech",
        "agadir",
        "fes",
        "fès",
        "casablanca",
        "tanger",
        "rabat",
        "essaouira",
        "ouarzazate",
        "dakhla",
        "tetouan",
        "séjour",
    ),
    "recettes": ("recette", "revenu", "devise", "mad", "dirham"),
    "engagements": ("budget", "engag", "dépense", "depense", "rubrique", "promotion"),
    "partenariats_aeriens": (
        "siège",
        "siege",
        "compagnie",
        "aérien",
        "aerien",
        "route",
        "vol",
        "ryanair",
        "easyjet",
        "transavia",
        "royal air",
    ),
}


class SqlTool:
    def __init__(
        self, router: ModelRouter, layer: SemanticLayer, glossary: Glossary, engine: QueryEngine
    ) -> None:
        self.router = router
        self.layer = layer
        self.glossary = glossary
        self.engine = engine
        self.template = PROMPT_PATH.read_text(encoding="utf-8")
        self.table_modules = {t: info["module"] for t, info in layer.tables.items()}

    @staticmethod
    def tables_utiles(question: str, autorisees: set[str]) -> set[str]:
        """Garde seulement les tables évoquées par la question : prompt plus court, SQL plus
        rapide sur CPU. Si aucune n'est reconnue, toutes les tables autorisées sont gardées."""
        texte = question.lower()
        choisies = {
            t for t, mots in MOTS_TABLE.items() if t in autorisees and any(m in texte for m in mots)
        }
        return choisies or set(autorisees)

    def _schema(self, tables: set[str]) -> str:
        """Schéma limité aux tables que le profil a le droit de voir."""
        lignes = []
        for name in sorted(tables):
            info = self.layer.tables[name]
            lignes.append(f"Table {name} : {info['description']}")
            lignes += [f"  - {c} : {d}" for c, d in info["columns"].items()]
        return "\n".join(lignes)

    def run(self, question: str, profil: str = "direction") -> SqlResult:
        res = SqlResult(question=question)
        try:
            autorisees = tables_for_profile(profil, self.table_modules)
        except UnsafeQueryError as e:
            return self._refus(res, str(e))
        res.etapes.append(f"Profil {profil} : tables autorisées = {', '.join(sorted(autorisees))}")

        prompt = self.template.format(
            schema=self._schema(self.tables_utiles(question, autorisees)),
            glossaire=self.glossary.context_for(question),
            question=question,
        )
        for essai in range(1, MAX_ESSAIS + 1):
            reponse = self.router.run("sql", prompt)
            sql = extract_sql(reponse.text)
            res.etapes.append(f"Essai {essai} : SQL généré par {reponse.model}")
            if sql.upper().startswith("IMPOSSIBLE"):
                return self._refus(
                    res,
                    "La question ne peut pas être traitée avec les QVD "
                    "disponibles pour ce profil.",
                )
            try:
                check = validate_sql(sql, autorisees)
                df = self.engine.run(check.sql)
            except UnsafeQueryError as e:
                if "Accès refusé" in str(e):
                    return self._refus(res, str(e))  # jamais de nouvel essai sur un refus d'accès
                erreur = str(e)
            except Exception as e:  # erreur d'exécution DuckDB (colonne inconnue...)
                erreur = str(e).splitlines()[0]
            else:
                res.sql = check.sql
                res.etapes.append("Requête validée par les garde-fous puis exécutée")
                if df.empty:
                    return self._refus(
                        res, "Aucune donnée ne correspond à cette question " "dans les QVD."
                    )
                res.donnees = df.astype(object).where(df.notna(), None).to_dict("records")
                res.sources = [{"qvd": f"{t}.qvd", "filtres": check.filtres} for t in check.tables]
                res.etapes.append(f"{len(df)} ligne(s) obtenue(s)")
                return res
            res.etapes.append(f"Erreur : {erreur} -> auto-correction")
            prompt += f"\n{sql}\n\nCette requête a échoué : {erreur}\nCorrige-la.\nSQL :"
        return self._refus(res, "Impossible de produire une requête valide.")

    @staticmethod
    def _refus(res: SqlResult, raison: str) -> SqlResult:
        res.refus = True
        res.raison = raison
        res.etapes.append(f"Refus : {raison}")
        return res
