"""Orchestrateur multi-agents : langue -> routage -> cloisonnement -> SQL et/ou RAG -> réponse.

C'est le point d'entrée du chatbot : Orchestrator.ask() renvoie le format du contrat de l'API.
Le routage est hybride : le LLM propose, des règles déterministes corrigent ses erreurs.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from onmt_assistant.agent.guardrails import PROFILS
from onmt_assistant.agent.sql_tool import SqlResult, SqlTool
from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.nlu.language import Langue, detect_language
from onmt_assistant.rag.rag_tool import RagResult, RagTool
from onmt_assistant.rag.rewriter import QueryRewriter

PROMPTS = Path(__file__).resolve().parents[3] / "config" / "prompts"

AGENTS = {
    "marches": "Agent Marchés",
    "saisonnalite": "Agent Saisonnalité",
    "budget": "Agent Budget",
    "general": "Agent Connaissances",
}
OUTILS = {"sql", "rag", "both", "hors_sujet"}

HORS_SUJET = {
    "fr": "Je suis l'assistant de l'ONMT : je réponds uniquement aux questions sur le tourisme "
          "au Maroc et les données de l'Office.",
    "en": "I am the ONMT assistant: I only answer questions about tourism in Morocco and the "
          "Office's data.",
    "es": "Soy el asistente de la ONMT: solo respondo a preguntas sobre el turismo en Marruecos "
          "y los datos de la Oficina.",
    "ar": "أنا مساعد المكتب الوطني المغربي للسياحة: "
          "أجيب فقط عن الأسئلة المتعلقة بالسياحة في المغرب.",
    "darija": "أنا المساعد ديال المكتب الوطني المغربي للسياحة: "
              "كنجاوب غير على الأسئلة ديال السياحة فالمغرب.",
    "darija_latin": "Ana l'assistant dyal ONMT: kanjaweb ghir 3la l'as2ila dyal siya7a f lmaghrib.",
}
REFUS = {
    "fr": "Je ne peux pas répondre à cette question avec les données disponibles",
    "en": "I cannot answer this question with the available data",
    "es": "No puedo responder a esta pregunta con los datos disponibles",
    "ar": "لا يمكنني الإجابة عن هذا السؤال بالمعطيات المتوفرة",
    "darija": "ما نقدرش نجاوب على هاد السؤال بالمعطيات اللي عندي",
    "darija_latin": "Ma n9derch njaweb 3la had so2al b data li 3endi",
}

MOTS_SQL = {"combien", "nombre", "total", "chhal", "évolution", "evolution", "classement",
            "top", "plus", "moins", "taux", "how", "many", "much", "budget", "montant",
            "شحال", "كم"}
MOTS_RAG = {"définition", "definition", "signifie", "veut", "dire", "quoi", "explique",
            "calcule", "méthode", "modules", "mean", "شنو", "ماهو", "chno"}

# Mot de la question -> table QVD concernée (pour le cloisonnement, avant tout outil)
MOTS_TABLES = {
    "budget": "engagements", "budgets": "engagements", "engagement": "engagements",
    "engagements": "engagements", "dépense": "engagements", "dépenses": "engagements",
    "siège": "partenariats_aeriens", "sièges": "partenariats_aeriens",
    "compagnie": "partenariats_aeriens", "compagnies": "partenariats_aeriens",
}
# Table -> domaine de confidentialité (mêmes domaines que PROFILS dans guardrails.py)
TABLE_DOMAINE = {"engagements": "finance", "partenariats_aeriens": "commercial"}

DEBUTS_SUITE = ("et ", "and ", "y ", "pareil", "même", "idem")


@dataclass
class Route:
    outil: str
    agent: str


def mots_de(texte: str) -> set[str]:
    return set(re.findall(r"\w+", texte.lower()))


def est_suite(question: str, historique: list[str]) -> bool:
    """Vrai si la question dépend de l'historique (« et en 2024 ? ») : seul cas de reformulation."""
    if not historique:
        return False
    q = question.strip().lower()
    return len(re.findall(r"\w+", q)) <= 3 or q.startswith(DEBUTS_SUITE)


def table_interdite(question: str, profil: str) -> str | None:
    """Renvoie la table visée par la question si son domaine est interdit au profil, sinon None."""
    domaines = PROFILS.get(profil)
    if domaines is None:
        return None
    for mot in mots_de(question):
        table = MOTS_TABLES.get(mot)
        if table and TABLE_DOMAINE[table] not in domaines:
            return table
    return None


def format_nombre(n: float) -> str:
    return f"{n:,.0f}".replace(",", " ")


def verifie_chiffres(texte: str, donnees: list[dict]) -> str:
    """Garantit que le chiffre exact calculé figure dans la réponse (anti-arrondi du LLM)."""
    if len(donnees) != 1:
        return texte
    chiffres_texte = re.sub(r"[\s\u202f\u00a0.,]", "", texte)
    manquants = []
    for v in donnees[0].values():
        if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) >= 1000:
            if str(round(v)) not in chiffres_texte:
                manquants.append(format_nombre(v))
    if manquants:
        texte += f" (valeur calculée : {', '.join(manquants)})"
    return texte


def json_safe(valeur):
    """Rend les données sérialisables en JSON (dates, numpy...)."""
    if isinstance(valeur, (datetime, date)):
        return valeur.isoformat()[:10]
    if hasattr(valeur, "item"):  # nombres numpy
        return valeur.item()
    return valeur


def guess_chart(donnees: list[dict]) -> dict | None:
    """Propose un graphique simple quand il y a plusieurs lignes : courbe (temps) ou barres."""
    if len(donnees) < 2:
        return None
    colonnes = list(donnees[0])
    numeriques = [c for c in colonnes if isinstance(donnees[0][c], (int, float))]
    autres = [c for c in colonnes if c not in numeriques]
    if not numeriques or not autres:
        return None
    x = autres[0]
    temporel = re.search(r"date|mois|annee|year|month", x, re.I)
    return {"type": "line" if temporel else "bar", "x": x, "y": numeriques[-1]}


class Orchestrator:
    def __init__(self, router: ModelRouter, sql_tool: SqlTool, rag_tool: RagTool,
                 rewriter: QueryRewriter | None = None) -> None:
        self.router = router
        self.sql_tool = sql_tool
        self.rag_tool = rag_tool
        self.rewriter = rewriter
        self.routing_prompt = (PROMPTS / "routing.txt").read_text(encoding="utf-8")
        self.final_prompt = (PROMPTS / "final_answer.txt").read_text(encoding="utf-8")

    # ---------- 1. routage hybride ----------
    def _route_llm(self, question: str) -> Route | None:
        try:
            texte = self.router.run("routing", self.routing_prompt.format(question=question),
                                    json_mode=True).text
            data = json.loads(texte)
            outil, agent = data.get("outil"), data.get("agent")
            if outil in OUTILS and agent in AGENTS:
                return Route(outil, agent)
        except Exception:  # noqa: S110 - repli sur les règles
            pass
        return None

    def route(self, question: str) -> Route:
        """Le LLM propose ; les règles corrigent ses erreurs connues."""
        mots = mots_de(question)
        chiffre, definition = bool(mots & MOTS_SQL), bool(mots & MOTS_RAG)
        llm = self._route_llm(question)
        if definition and not chiffre:  # « Que veut dire TCAM ? » -> jamais de SQL
            return Route("rag", llm.agent if llm else "general")
        if llm is None:
            if chiffre and definition:
                return Route("both", "general")
            return Route("sql", "general") if chiffre else Route("rag", "general")
        if chiffre and llm.outil == "rag":  # question chiffrée -> le calcul est obligatoire
            return Route("sql", llm.agent)
        return llm

    # ---------- 2. réponse finale ----------
    def _redige(self, question: str, sql: SqlResult, rag: RagResult | None,
                langue: Langue) -> str:
        resultats = json.dumps(sql.donnees[:20], ensure_ascii=False, default=json_safe)
        contexte = rag.reponse if rag and not rag.refus else "aucune"
        prompt = self.final_prompt.format(question=question, resultats=resultats,
                                          contexte=contexte, consigne=langue.consigne)
        return self.router.run("report", prompt).text.strip()

    # ---------- point d'entrée ----------
    def ask(self, question: str, profil: str = "direction",
            historique: list[dict] | None = None) -> dict:
        langue = detect_language(question)
        etapes = [f"Langue détectée : {langue.nom}"]
        anciennes = [m["content"] for m in (historique or []) if m.get("role") == "user"]

        requete = question
        if self.rewriter and est_suite(question, anciennes):
            requete = self.rewriter.rewrite(question, anciennes)
            if requete != question:
                etapes.append(f"Question de suite reformulée : {requete}")

        route = self.route(requete)
        agent = AGENTS[route.agent]
        etapes.append(f"Routage : outil = {route.outil}, {agent}")

        reponse = {"reponse": "", "langue": langue.code, "agents": [agent], "etapes": etapes,
                   "sql": "", "sources": [], "donnees": [], "graphique": None, "refus": False}

        if route.outil == "hors_sujet":
            reponse.update(reponse=HORS_SUJET[langue.code], refus=True)
            return reponse

        interdite = table_interdite(requete, profil)
        if interdite:  # cloisonnement appliqué AVANT le SQL et le RAG (exigence 23)
            etapes.append(f"Cloisonnement : table {interdite} interdite au profil {profil}")
            reponse.update(reponse=f"{REFUS[langue.code]} (profil {profil})", refus=True)
            return reponse

        rag = None
        if route.outil in {"rag", "both"}:
            rag = self.rag_tool.run(requete, consigne=langue.consigne)
            etapes += rag.etapes
            reponse["sources"] += rag.sources
            if route.outil == "rag":
                reponse.update(reponse=rag.reponse, refus=rag.refus)
                return reponse

        sql = self.sql_tool.run(requete, profil=profil)
        etapes += sql.etapes
        if sql.refus:
            if rag and not rag.refus:  # repli : on garde la réponse documentaire valide
                etapes.append("Aucun calcul possible : réponse fondée sur les documents")
                reponse.update(reponse=rag.reponse)
                return reponse
            reponse.update(reponse=f"{REFUS[langue.code]} : {sql.raison}", refus=True)
            return reponse

        donnees = [{k: json_safe(v) for k, v in ligne.items()} for ligne in sql.donnees]
        reponse.update(sql=sql.sql, donnees=donnees, graphique=guess_chart(donnees),
                       sources=sql.sources + reponse["sources"])
        texte = self._redige(question, sql, rag, langue)
        reponse["reponse"] = verifie_chiffres(texte, donnees)
        etapes.append("Réponse finale rédigée à partir des résultats calculés")
        return reponse