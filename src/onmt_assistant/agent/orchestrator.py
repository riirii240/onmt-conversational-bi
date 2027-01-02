"""Orchestrateur multi-agents : langue -> routage -> cloisonnement -> SQL et/ou RAG -> réponse.

C'est le point d'entrée du chatbot : Orchestrator.ask() renvoie le format du contrat de l'API.
Le routage est hybride : le LLM propose, des règles déterministes corrigent ses erreurs.
"""

from __future__ import annotations

import copy
import json
import re
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from onmt_assistant.agent.guardrails import PROFILS
from onmt_assistant.agent.sql_tool import SqlResult, SqlTool
from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.nlu.language import Langue, detect_language
from onmt_assistant.rag.glossary import Glossary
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

MOTS_SQL = {
    "combien",
    "nombre",
    "total",
    "chhal",
    "évolution",
    "evolution",
    "classement",
    "top",
    "plus",
    "moins",
    "taux",
    "how",
    "many",
    "much",
    "budget",
    "montant",
    "شحال",
    "كم",
}
MOTS_RAG = {
    "définition",
    "definition",
    "signifie",
    "veut",
    "dire",
    "quoi",
    "explique",
    "calcule",
    "méthode",
    "modules",
    "mean",
    "شنو",
    "ماهو",
    "chno",
}

# Vocabulaire du domaine : sert à reconnaître une question hors sujet quand tout a échoué
MOTS_TOURISME = {
    "tourisme",
    "touriste",
    "touristes",
    "tourism",
    "tourist",
    "tourists",
    "turismo",
    "turistas",
    "arrivée",
    "arrivées",
    "arrivees",
    "arrivals",
    "nuitée",
    "nuitées",
    "nuitees",
    "hôtel",
    "hôtels",
    "hotel",
    "hotels",
    "occupation",
    "marché",
    "marchés",
    "destination",
    "onmt",
    "maroc",
    "morocco",
    "marruecos",
    "budget",
    "engagements",
    "recettes",
    "mre",
    "tcam",
    "kpi",
    "siège",
    "sièges",
    "aérien",
    "aériens",
    "siya7a",
    "marrakech",
    "agadir",
    "fès",
    "fes",
    "tanger",
    "casablanca",
    "rabat",
    "essaouira",
    "ouarzazate",
    "السياحة",
    "سياح",
    "السياح",
    "المغرب",
    "ليلة",
    "مراكش",
    "فمراكش",
}

# Mot de la question -> table QVD concernée (pour le cloisonnement, avant tout outil)
MOTS_TABLES = {
    "budget": "engagements",
    "budgets": "engagements",
    "engagement": "engagements",
    "engagements": "engagements",
    "dépense": "engagements",
    "dépenses": "engagements",
    "siège": "partenariats_aeriens",
    "sièges": "partenariats_aeriens",
    "compagnie": "partenariats_aeriens",
    "compagnies": "partenariats_aeriens",
}
# Table -> domaine de confidentialité (mêmes domaines que PROFILS dans guardrails.py)
TABLE_DOMAINE = {"engagements": "finance", "partenariats_aeriens": "commercial"}

LANGUES_A_TRADUIRE = {"ar", "darija", "darija_latin"}
PROMPT_TRADUCTION = (
    "Traduis cette question en français, sans y répondre et sans rien ajouter.\n"
    "Vocabulaire : ليلة / ليالي / lila = nuitées ; السياح / siya7 = touristes ; "
    "دازو / dazo = ont passé ; شحال / chhal = combien ; ف + ville = à la ville.\n"
    "Question : {question}\nTraduction :"
)

SALUTATIONS = {
    "bonjour",
    "salut",
    "bonsoir",
    "hello",
    "hi",
    "hey",
    "merci",
    "thanks",
    "hola",
    "gracias",
    "salam",
    "slm",
    "cc",
    "coucou",
    "ok",
    "السلام",
    "عليكم",
    "مرحبا",
    "شكرا",
    "صباح",
    "الخير",
    "labas",
    "cv",
    "ça",
    "va",
    "comment",
    "vas",
}
ACCUEIL = {
    "fr": "Bonjour ! Je suis l'assistant de l'ONMT. Posez-moi une question sur les arrivées, "
    "les nuitées, les marchés ou les indicateurs du tourisme au Maroc.",
    "en": "Hello! I am the ONMT assistant. Ask me about arrivals, overnight stays, markets "
    "or tourism indicators in Morocco.",
    "es": "¡Hola! Soy el asistente de la ONMT. Pregúnteme sobre llegadas, pernoctaciones, "
    "mercados o indicadores turísticos de Marruecos.",
    "ar": "مرحبا! أنا مساعد المكتب الوطني المغربي للسياحة. اسألني عن الوافدين أو ليالي المبيت.",
    "darija": "مرحبا! أنا المساعد ديال ONMT. سولني على السياح، الليالي ولا المؤشرات ديال السياحة.",
    "darija_latin": "Salam! Ana l'assistant dyal ONMT. Swelni 3la siya7, lyali wla l'mo2acharat.",
}


class EtapesLive(list):
    """Liste d'étapes qui prévient l'API à chaque ajout (streaming réel du raisonnement)."""

    def __init__(self, rappel=None) -> None:
        super().__init__()
        self.rappel = rappel

    def append(self, etape) -> None:
        super().append(etape)
        if self.rappel:
            self.rappel(etape)

    def extend(self, etapes) -> None:
        for etape in etapes:
            self.append(etape)

    def __iadd__(self, etapes):
        self.extend(etapes)
        return self


MARCHES_MEMO = [
    "france",
    "espagne",
    "allemagne",
    "italie",
    "royaume-uni",
    "belgique",
    "pays-bas",
    "etats-unis",
    "états-unis",
    "portugal",
    "chine",
    "mre",
]
VILLES_MEMO = [
    "marrakech",
    "agadir",
    "casablanca",
    "tanger",
    "fes",
    "fès",
    "rabat",
    "essaouira",
    "ouarzazate",
    "dakhla",
    "tetouan",
]


def memoire_conversation(anciennes: list[str]) -> str:
    """Résume ce qui a été dit sur TOUTE la conversation (dernier marché, ville, année cités),
    pour résoudre « ce marché », « cette ville », « la même année » même 50 échanges plus tard."""
    marche = ville = annee = None
    for question in anciennes:
        texte = question.lower()
        annees = re.findall(r"\b20\d\d\b", texte)
        annee = annees[-1] if annees else annee
        marche = next((m for m in MARCHES_MEMO if m in texte), marche)
        ville = next((v for v in VILLES_MEMO if v in texte), ville)
    parties = [
        f"{nom} {valeur}"
        for nom, valeur in (("marché", marche), ("ville", ville), ("année", annee))
        if valeur
    ]
    return f"Contexte mémorisé : {', '.join(parties)}" if parties else ""


MOTS_NOTE = {"note", "rapport", "briefing", "synthèse"}
MOTS_DOSSIER = {"réunion", "reunion", "benchmarking", "dossier", "conseil", "comex"}
VERBES_NOTE = {
    "prépare",
    "prepare",
    "préparer",
    "génère",
    "genere",
    "générer",
    "rédige",
    "redige",
    "rédiger",
    "produis",
    "fais",
    "établis",
}
VERBES_MODIF = {
    "ajoute",
    "ajouter",
    "retire",
    "supprime",
    "enlève",
    "traduis",
    "adapte",
    "intègre",
    "integre",
    "change",
}


def audience_de(texte: str) -> tuple[str, str | None]:
    """Audience et destination d'une note demandée en langage naturel (exigence 19)."""
    bas = texte.lower()
    ville = next((v for v in VILLES_MEMO if v in bas), None)
    destination = ville.capitalize().replace("Fès", "Fes") if ville else None
    if "ministre" in bas:
        return "ministre", destination
    if "omt" in bas or "international" in bas or "unwto" in bas:
        return "omt", destination
    if destination or "régional" in bas or "regional" in bas or "territorial" in bas:
        return "regional", destination
    return "dg", destination


def est_salutation(question: str) -> bool:
    mots = mots_de(question)
    return bool(mots) and len(mots) <= 4 and mots <= SALUTATIONS


DEBUTS_SUITE = ("et ", "and ", "y ", "pareil", "même", "idem")

# Comparaisons, classements, évolutions et analyses : toujours un calcul SQL d'abord
MOTS_ANALYSE = {
    "pourquoi",
    "analyse",
    "analyser",
    "analysez",
    "recommandation",
    "recommandations",
    "recommande",
    "recommander",
    "conseil",
    "conseils",
    "stratégie",
    "strategie",
    "diagnostic",
    "why",
    "recommend",
    "actions",
    "action",
}
MOTS_SQL |= MOTS_ANALYSE | {
    "compare",
    "comparer",
    "comparez",
    "comparaison",
    "vs",
    "versus",
    "répartition",
    "repartition",
    "meilleur",
    "meilleurs",
    "principaux",
    "premiers",
    "hausse",
    "baisse",
    "progression",
    "part",
    "parts",
    "mensuelle",
    "mensuel",
    "annuel",
    "annuelle",
    "moyenne",
    "chiffre",
    "chiffres",
    "volume",
    "statistiques",
    "stats",
    "bilan",
}
AGENT_MOTS = {
    "budget": {
        "budget",
        "budgets",
        "engagements",
        "dépenses",
        "depenses",
        "sièges",
        "sieges",
        "compagnie",
        "compagnies",
        "ryanair",
        "easyjet",
        "aérien",
        "aeriens",
        "aériens",
    },
    "saisonnalite": {
        "nuitées",
        "nuitees",
        "nuitée",
        "occupation",
        "mois",
        "saison",
        "été",
        "hiver",
        "destination",
        "destinations",
        "ville",
        "villes",
        "marrakech",
        "agadir",
        "fes",
        "fès",
        "casablanca",
        "tanger",
        "rabat",
        "essaouira",
    },
    "marches": {
        "marché",
        "marchés",
        "marche",
        "marches",
        "pays",
        "france",
        "espagne",
        "mre",
        "allemagne",
        "italie",
        "arrivées",
        "arrivees",
        "touristes",
        "recettes",
    },
}


def agent_par_mots(mots: set[str], defaut: str) -> str:
    for agent, vocabulaire in AGENT_MOTS.items():
        if mots & vocabulaire:
            return agent
    return defaut


def format_valeur(v: float) -> str:
    if float(v).is_integer() or abs(v) >= 1000:
        return format_nombre(v)
    return f"{v:.1f}".replace(".", ",")


LIBELLES = {
    "arrivees": "arrivées",
    "nuitees": "nuitées",
    "sieges": "sièges",
    "recettes mad": "MAD de recettes",
    "montant mad": "MAD engagés",
    "taux occupation": "% de taux d'occupation",
}


def libelle(colonne: str) -> str:
    nom = re.sub(r"^(total|somme|sum|nb|nombre)_", "", colonne.lower()).replace("_", " ")
    for cle, joli in LIBELLES.items():
        if cle in nom:
            return joli
    return nom


def reponse_directe(donnees: list[dict], sources: list[dict]) -> str | None:
    """Réponse instantanée pour un résultat d'une seule ligne (pas d'appel au LLM 7B)."""
    if len(donnees) != 1 or len(donnees[0]) > 3:
        return None
    nombres = {
        k: v
        for k, v in donnees[0].items()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    }
    if not nombres or len(nombres) > 2:
        return None
    valeurs = " et ".join(f"{format_valeur(v)} {libelle(k)}" for k, v in nombres.items())
    autres = [str(v) for k, v in donnees[0].items() if k not in nombres]
    perimetre = f" ({', '.join(autres)})" if autres else ""
    texte = f"Résultat : {valeurs}{perimetre}."
    if sources and sources[0].get("filtres"):
        texte += f"\nPérimètre : {sources[0]['filtres']} — source {sources[0]['qvd']}."
    return texte


def chiffres_cles(donnees: list[dict]) -> tuple[str, set[int]]:
    """Calcule en Python (et non par le LLM) les chiffres clés d'un résultat sur plusieurs lignes.

    Renvoie le constat rédigé et l'ensemble des nombres autorisés dans la réponse.
    """
    autorises = {
        round(v)
        for ligne in donnees
        for v in ligne.values()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    }
    if len(donnees) < 2:
        return "", autorises
    colonnes = list(donnees[0])
    nums = [c for c in colonnes if isinstance(donnees[0][c], (int, float))]
    etiquettes = [c for c in colonnes if c not in nums]
    if not nums or not etiquettes:
        return "", autorises
    x, y = etiquettes[0], nums[-1]
    valeurs = [float(ligne[y] or 0) for ligne in donnees]
    total = sum(valeurs)
    i_max, i_min = valeurs.index(max(valeurs)), valeurs.index(min(valeurs))
    nom = libelle(y)
    autorises |= {round(total)}
    if "taux" in y.lower() or "pct" in y.lower() or "part" in y.lower():
        moyenne = total / len(valeurs)
        lignes = [f"Moyenne : {format_valeur(moyenne)} {nom}."]
        autorises |= {round(moyenne)}
    else:
        lignes = [f"Total : {format_nombre(total)} {nom}."]
    lignes.append(
        f"Maximum : {format_valeur(valeurs[i_max])} ({donnees[i_max][x]}) ; "
        f"minimum : {format_valeur(valeurs[i_min])} ({donnees[i_min][x]})."
    )
    temporel = re.search(r"date|mois|annee|year|month", x, re.I)
    if temporel and valeurs[0]:
        evolution = (valeurs[-1] - valeurs[0]) / valeurs[0] * 100
        autorises |= {round(evolution), round(abs(evolution))}
        lignes.append(
            f"Évolution entre {donnees[0][x]} et {donnees[-1][x]} : "
            f"{evolution:+.1f} %".replace(".", ",") + "."
        )
    elif total:
        part = valeurs[0] / total * 100
        autorises |= {round(part)}
        lignes.append(f"{donnees[0][x]} représente {part:.1f} % du total.".replace(".", ",", 1))
    return "\n".join(lignes), autorises


def retire_chiffres_inventes(texte: str, autorises: set[int]) -> tuple[str, int]:
    """Supprime les phrases contenant un grand nombre absent des résultats (anti-hallucination)."""
    gardees, retirees = [], 0
    for phrase in re.split(r"(?<=[.!?])\s+|\n", texte):
        nombres = [int(re.sub(r"\D", "", n)) for n in NOMBRE.findall(phrase)]
        inventes = [n for n in nombres if n >= 10000 and n not in autorises]
        if inventes:
            retirees += 1
        elif phrase.strip() and not re.fullmatch(r"\d+\.?", phrase.strip()):
            gardees.append(phrase.strip())
    return "\n".join(gardees), retirees


MOIS_ET_JUGEMENTS = (
    r"\b(en\s+|au mois d[e']\s*)?(janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|"
    r"septembre|octobre|novembre|décembre|decembre)\b|\b(sont|est|soient)?\s*(faibles?|"
    r"élevée?s?|elevee?s?|bas(ses?)?|hautes?|baissent|baisse|chutent|augmentent|montent)\b"
)


def question_donnees(question: str) -> str:
    """Pour une demande d'analyse, ne garde que la partie « données » à calculer."""
    texte = re.sub(
        r"\b(et\s+)?(donne[rz]?|propose[rz]?|fais|fai[st]es)(-moi)?\s+(des|une|un|les)\s+\w+",
        " ",
        question,
        flags=re.I,
    )
    texte = re.sub(MOIS_ET_JUGEMENTS, " ", texte, flags=re.I)  # comparer à toute l'année
    mots = [m for m in texte.split() if m.lower().strip("?,.") not in MOTS_ANALYSE]
    sujet = " ".join(mots).strip(" ?.,") or question
    return f"Évolution mensuelle, mois par mois sur toute l'année, pour : {sujet}"


NOMBRE = re.compile(r"\d{1,3}(?:[ \u202f\u00a0]\d{3})+|\d{4,}")


@dataclass
class Route:
    outil: str
    agent: str


def mots_de(texte: str) -> set[str]:
    return set(re.findall(r"\w+", texte.lower()))


def hors_domaine(question: str) -> bool:
    """Vrai si la question ne contient aucun mot du vocabulaire touristique."""
    return not mots_de(question) & MOTS_TOURISME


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
    """Garantit que le chiffre exact calculé figure dans la réponse.

    - un seul grand nombre attendu et le LLM en a écrit un faux -> on le remplace ;
    - sinon on ajoute la valeur calculée à la fin.
    """
    if len(donnees) != 1:
        return texte
    grands = [
        v
        for v in donnees[0].values()
        if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) >= 1000
    ]
    chiffres_texte = re.sub(r"[\s\u202f\u00a0.,]", "", texte)
    manquants = [v for v in grands if str(round(v)) not in chiffres_texte]
    if not manquants:
        return texte
    if len(grands) == 1:
        juste = format_nombre(grands[0])

        def remplace(m: re.Match) -> str:  # années (4 chiffres) laissées intactes
            return juste if len(re.sub(r"\D", "", m.group())) >= 5 else m.group()

        corrige = NOMBRE.sub(remplace, texte)
        if corrige != texte:
            return corrige
    return texte + f" (valeur calculée : {', '.join(format_nombre(v) for v in manquants)})"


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
    def __init__(
        self,
        router: ModelRouter,
        sql_tool: SqlTool,
        rag_tool: RagTool,
        rewriter: QueryRewriter | None = None,
    ) -> None:
        self.router = router
        self.sql_tool = sql_tool
        self.rag_tool = rag_tool
        self.rewriter = rewriter
        self.routing_prompt = (PROMPTS / "routing.txt").read_text(encoding="utf-8")
        self.final_prompt = (PROMPTS / "final_answer.txt").read_text(encoding="utf-8")
        self.analysis_prompt = (PROMPTS / "analysis.txt").read_text(encoding="utf-8")
        self._derniers_rapports: dict[str, str] = {}  # dernière note générée, par profil
        self._cache: OrderedDict = OrderedDict()  # questions déjà calculées (démo instantanée)

    # ---------- 1. routage hybride ----------
    def _route_llm(self, question: str) -> Route | None:
        try:
            texte = self.router.run(
                "routing", self.routing_prompt.format(question=question), json_mode=True
            ).text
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
        # Cas évidents : décidés par les règles, sans appel au LLM (gain de 3 à 5 s)
        if chiffre and not definition and not hors_domaine(question):
            return Route("sql", agent_par_mots(mots, "marches"))
        if definition and not chiffre and not hors_domaine(question):
            return Route("rag", agent_par_mots(mots, "general"))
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

    def _traduit(self, question: str) -> str:
        """Traduit une question arabe / Darija en français pour les outils SQL et RAG."""
        try:
            prompt = PROMPT_TRADUCTION.format(question=question)
            texte = self.router.run("rewrite", prompt).text
        except Exception:  # noqa: S110 - on garde la question d'origine
            return question
        lignes = [ligne.strip(' "«»') for ligne in texte.strip().splitlines() if ligne.strip()]
        return lignes[0] if lignes else question

    # ---------- 2. réponse finale ----------
    def _redige(
        self,
        question: str,
        sql: SqlResult,
        rag: RagResult | None,
        langue: Langue,
        analyse: bool = False,
    ) -> str:
        resultats = json.dumps(sql.donnees[:30], ensure_ascii=False, default=json_safe)
        contexte = rag.reponse if rag and not rag.refus else "aucune"
        if analyse:
            constat, _ = chiffres_cles(sql.donnees)
            prompt = self.analysis_prompt.format(
                question=question,
                chiffres=constat or resultats,
                resultats=resultats,
                contexte="" if contexte == "aucune" else f"- {contexte}",
                consigne=langue.consigne,
            )
        else:
            prompt = self.final_prompt.format(
                question=question, resultats=resultats, contexte=contexte, consigne=langue.consigne
            )
        return self.router.run("report", prompt).text.strip()

    # ---------- point d'entrée ----------
    def ask(
        self,
        question: str,
        profil: str = "direction",
        historique: list[dict] | None = None,
        on_etape=None,
    ) -> dict:
        if not question.strip():  # une question vide ne doit jamais déclencher d'outil
            return {
                "reponse": "Pose une question sur le tourisme au Maroc.",
                "langue": "fr",
                "agents": [],
                "etapes": ["Question vide ignorée"],
                "sql": "",
                "sources": [],
                "donnees": [],
                "graphique": None,
                "refus": True,
            }

        langue = detect_language(question)
        etapes = EtapesLive(on_etape)
        etapes.append(f"Langue détectée : {langue.nom}")
        if est_salutation(question):  # réponse instantanée, sans appel au LLM
            etapes.append("Salutation : réponse directe, sans appel au LLM")
            return {
                "reponse": ACCUEIL[langue.code],
                "langue": langue.code,
                "agents": [],
                "etapes": list(etapes),
                "sql": "",
                "sources": [],
                "donnees": [],
                "graphique": None,
                "refus": False,
            }
        anciennes = [m["content"] for m in (historique or []) if m.get("role") == "user"]
        cle = (question.strip().lower(), profil)
        if not est_suite(question, anciennes) and cle in self._cache:
            resultat = copy.deepcopy(self._cache[cle])
            etapes.append("Question déjà calculée : réponse renvoyée depuis le cache")
            resultat["etapes"] = list(etapes) + resultat["etapes"][1:]
            return resultat

        requete = question
        if self.rewriter and est_suite(question, anciennes):
            memoire = memoire_conversation(anciennes)
            requete = self.rewriter.rewrite(question, anciennes + ([memoire] if memoire else []))
            if requete != question:
                etapes.append(f"Question de suite reformulée : {requete}")

        if langue.code in LANGUES_A_TRADUIRE:
            requete = self._traduit(requete)
            etapes.append(f"Question traduite pour les outils : {requete}")

        special = self._outil_special(requete, profil, langue, etapes)
        if special is not None:
            if not special.get("lien") and not special["refus"]:
                self._memorise(cle, special)
            return special

        route = self.route(requete)
        agent = AGENTS[route.agent]
        etapes.append(f"Routage : outil = {route.outil}, {agent}")

        reponse = {
            "reponse": "",
            "langue": langue.code,
            "agents": [agent],
            "etapes": etapes,
            "sql": "",
            "sources": [],
            "donnees": [],
            "graphique": None,
            "refus": False,
        }

        if route.outil == "hors_sujet":
            reponse.update(reponse=HORS_SUJET[langue.code], refus=True)
            return reponse

        if hors_domaine(requete) and not mots_de(requete) & (MOTS_SQL | MOTS_RAG):
            etapes.append("Aucun mot du domaine touristique : question hors sujet")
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
                if rag.refus and hors_domaine(question):
                    etapes.append("Aucun mot du domaine touristique : question hors sujet")
                    reponse.update(reponse=HORS_SUJET[langue.code], refus=True)
                    return reponse
                reponse.update(reponse=rag.reponse, refus=rag.refus)
                if not rag.refus:
                    self._memorise(cle, reponse)
                return reponse

        analyse = bool(mots_de(requete) & MOTS_ANALYSE)
        question_sql = question_donnees(requete) if analyse else requete
        if analyse:
            etapes.append(f"Analyse demandée : données à calculer = {question_sql}")
        sql = self.sql_tool.run(question_sql, profil=profil)
        etapes += sql.etapes
        if sql.refus:
            if rag and not rag.refus:  # repli : on garde la réponse documentaire valide
                etapes.append("Aucun calcul possible : réponse fondée sur les documents")
                reponse.update(reponse=rag.reponse)
                return reponse
            if hors_domaine(question):
                etapes.append("Aucun mot du domaine touristique : question hors sujet")
                reponse.update(reponse=HORS_SUJET[langue.code], refus=True)
                return reponse
            reponse.update(reponse=f"{REFUS[langue.code]} : {sql.raison}", refus=True)
            return reponse

        donnees = [{k: json_safe(v) for k, v in ligne.items()} for ligne in sql.donnees]
        reponse.update(
            sql=sql.sql,
            donnees=donnees,
            graphique=guess_chart(donnees),
            sources=sql.sources + reponse["sources"],
        )
        directe = None if analyse or langue.code != "fr" else reponse_directe(donnees, sql.sources)
        if directe:
            reponse["reponse"] = directe
            etapes.append("Résultat unique : réponse directe, sans appel au LLM")
        else:
            texte = verifie_chiffres(self._redige(question, sql, rag, langue, analyse), donnees)
            constat, autorises = chiffres_cles(donnees)
            texte, retirees = retire_chiffres_inventes(texte, autorises)
            if retirees:
                etapes.append(
                    f"Contrôle : {retirees} phrase(s) avec un chiffre non calculé retirée(s)"
                )
            if analyse and constat:
                texte = f"Constat (calculé) :\n{constat}\n{texte}"
                etapes.append("Chiffres clés calculés en Python, commentés par le LLM")
            reponse["reponse"] = texte or constat or REFUS[langue.code]
            etapes.append(
                "Analyse et pistes d'action rédigées à partir des résultats"
                if analyse
                else "Réponse finale rédigée à partir des résultats calculés"
            )
        self._memorise(cle, reponse)
        return reponse

    # ---------- outils métier déterministes (exigences 13, 16, 17 à 20) ----------
    def _reponse(self, langue: Langue, agent: str, etapes: list, **champs) -> dict:
        reponse = {
            "reponse": "",
            "langue": langue.code,
            "agents": [agent],
            "etapes": etapes,
            "sql": "",
            "sources": [],
            "donnees": [],
            "graphique": None,
            "refus": False,
        }
        reponse.update(champs)
        return reponse

    def _outil_special(self, question: str, profil: str, langue: Langue, etapes) -> dict | None:
        engine = getattr(self.sql_tool, "engine", None)
        if engine is None:  # outils de test sans moteur de données
            return None
        from onmt_assistant.generation import matrices, report  # import local : module lourd
        from onmt_assistant.monitoring.job import lire_alertes
        from onmt_assistant.semantic import kpis_perso

        mots = mots_de(question)
        annees = [int(a) for a in re.findall(r"\b20\d\d\b", question)]
        annee = annees[-1] if annees else None

        definition = kpis_perso.detecter_definition(question)
        if definition:
            return self._creer_kpi(*definition, profil, langue, etapes)

        if mots & {"bcg", "butler"} or "matrice" in mots:
            territoire = mots & {
                "destination",
                "destinations",
                "région",
                "régions",
                "regions",
                "villes",
                "territoires",
                "territorial",
            }
            axe = "destinations" if territoire else "marches"
            try:
                matrice = matrices.matrice_bcg(engine, axe, annee)
            except ValueError as erreur:
                return self._reponse(
                    langue, "Agent Marchés", etapes, reponse=str(erreur), refus=True
                )
            etapes.append(
                f"Matrice BCG et diagnostic Butler calculés en SQL ({axe}, " f"{matrice['annee']})"
            )
            return self._reponse(
                langue,
                "Agent Marchés" if axe == "marches" else "Agent Territorial",
                etapes,
                reponse=matrices.resume_bcg(matrice),
                donnees=matrice["donnees"],
                graphique=matrice["graphique"],
                sources=[
                    {
                        "qvd": f"{'arrivees' if axe == 'marches' else 'nuitees'}.qvd",
                        "filtres": f"années {matrice['annee'] - 1} et {matrice['annee']}",
                    }
                ],
            )

        from onmt_assistant.generation import benchmark as bench

        comparaison = {"benchmark", "benchmarking", "compare", "comparer", "comparaison", "vs"}
        pays = bench.pays_cites(question)
        if pays and mots & comparaison and "maroc" in mots:  # pays vs marché émetteur
            resultat = bench.benchmark(pays)
            etapes.append(
                f"Benchmark international : Maroc vs {', '.join(pays)} "
                "(données externes sourcées, config/benchmark_externe.yaml)"
            )
            return self._reponse(
                langue,
                "Agent COMEX",
                etapes,
                reponse=resultat["texte"],
                donnees=resultat["donnees"],
                graphique=resultat["graphique"],
                sources=[
                    {"document": "benchmark_externe.yaml", "type": "données externes sourcées"}
                ],
            )

        if mots & MOTS_DOSSIER and mots & VERBES_NOTE:
            return self._dossier_multi_etapes(question, engine, profil, annee, langue, etapes)

        precedent = self._derniers_rapports.get(profil)
        if precedent and mots & MOTS_NOTE and mots & VERBES_MODIF:
            rapport = report.stockage.charger(precedent)
            if rapport:
                changement = report.modifier(rapport, question, engine, profil, self.router)
                etapes.append(f"Note {rapport['id']} modifiée sans régénération : {changement}")
                return self._reponse(
                    langue,
                    "Agent COMEX",
                    etapes,
                    reponse=changement,
                    refus=changement.startswith("Refus"),
                    lien=self._lien(rapport, profil),
                )

        if mots & MOTS_NOTE and mots & VERBES_NOTE:
            audience, destination = audience_de(question)
            etapes.append(f"Note stratégique : audience {audience}, calculs SQL sur les QVD")
            rapport = report.generer(
                engine,
                profil,
                audience,
                annee,
                destination,
                self.router,
                lire_alertes().get("alertes", []),
            )
            self._derniers_rapports[profil] = rapport["id"]
            etapes.append(
                f"Classification automatique : {rapport['classification']} ; "
                "note chiffrée dans l'espace souverain"
            )
            sources = sorted(
                {src for s in rapport["sections"] for src in s["sources"] if src.endswith(".qvd")}
            )
            return self._reponse(
                langue,
                "Agent COMEX",
                etapes,
                reponse=report.resume_chat(rapport),
                sources=[{"qvd": s, "filtres": f"année {rapport['annee']}"} for s in sources],
                lien=self._lien(rapport, profil),
            )
        return None

    def _dossier_multi_etapes(self, question, engine, profil, annee, langue, etapes) -> dict:
        """Une instruction, plusieurs étapes enchaînées seules : collecte des 3 modules, calcul
        des KPI, benchmarking, note, e-mail (exigence 10)."""
        from onmt_assistant.agent.guardrails import PROFILS
        from onmt_assistant.generation import matrices, report
        from onmt_assistant.monitoring.job import lire_alertes

        autorises = set(PROFILS.get(profil, set()))
        modules = {
            "performance": "arrivees, nuitees, recettes",
            "finance": "engagements",
            "commercial": "partenariats_aeriens",
        }
        collectes = [f"{m} ({t})" for m, t in modules.items() if m in autorises]
        etapes.append("Étape 1/5 — collecte des QVD autorisés : " + " ; ".join(collectes))
        rapport = report.generer(
            engine, profil, "dg", annee, None, self.router, lire_alertes().get("alertes", [])
        )
        etapes.append("Étape 2/5 — KPI calculés en SQL : ATI, TCA, TCAM, DMS, DMT, ICME, ISM, CGT")
        bcg = matrices.matrice_bcg(engine, "marches", rapport["annee"])
        etapes.append(
            f"Étape 3/5 — benchmarking des marchés {rapport['annee'] - 1} → "
            f"{rapport['annee']} (matrice BCG)"
        )
        self._derniers_rapports[profil] = rapport["id"]
        etapes.append(f"Étape 4/5 — note rédigée et classée {rapport['classification']}")
        etapes.append("Étape 5/5 — e-mail préparé pour direction.strategie@onmt.ma (note jointe)")
        lien = self._lien(rapport, profil)
        lien["email"] = f"/rapports/{rapport['id']}/email?profil={profil}"
        texte = (
            f"Dossier préparé en 5 étapes autonomes.\n{report.resume_chat(rapport)}\n"
            f"{matrices.resume_bcg(bcg)}"
        )
        return self._reponse(
            langue,
            "Agent COMEX",
            etapes,
            reponse=texte,
            lien=lien,
            donnees=bcg["donnees"],
            graphique=bcg["graphique"],
            sources=[
                {"qvd": f"{t.strip()}.qvd", "filtres": f"année {rapport['annee']}"}
                for m, tables in modules.items()
                if m in autorises
                for t in tables.split(",")
            ],
        )

    @staticmethod
    def _lien(rapport: dict, profil: str) -> dict:
        return {
            "type": "rapport",
            "id": rapport["id"],
            "titre": rapport["titre"],
            "classification": rapport["classification"],
            "url": f"/rapports/{rapport['id']}?profil={profil}",
        }

    def _creer_kpi(self, nom: str, formule: str, profil: str, langue: Langue, etapes) -> dict:
        from onmt_assistant.semantic import kpis_perso

        etapes.append(f"Nouvel indicateur « {nom} » : vérification du calcul sur les QVD")
        essai = self.sql_tool.run(
            f"Calcule l'indicateur {nom} pour la dernière année disponible, défini par : "
            f"{formule}",
            profil=profil,
        )
        etapes += essai.etapes
        if essai.refus:
            return self._reponse(
                langue,
                "Agent Connaissances",
                etapes,
                refus=True,
                reponse=f"Indicateur non créé : la définition ne se calcule pas "
                f"sur les QVD ({essai.raison}).",
            )
        code, kpi = kpis_perso.ajouter(nom, formule, auteur=profil)
        layer = getattr(self.sql_tool, "layer", None)
        if layer is not None:
            layer.kpis[code] = {k: kpi[k] for k in ("nom", "definition", "formule", "synonymes")}
            self.sql_tool.glossary = Glossary(layer.kpis)
        donnees = [{k: json_safe(v) for k, v in ligne.items()} for ligne in essai.donnees]
        etapes.append("Indicateur enregistré : disponible pour tous, persistant")
        nombres = [
            v for ligne in donnees[:1] for v in ligne.values() if isinstance(v, (int, float))
        ]
        valeur = " ; ".join(format_valeur(v) for v in nombres) or "voir les données"
        return self._reponse(
            langue,
            "Agent Connaissances",
            etapes,
            sql=essai.sql,
            donnees=donnees,
            sources=essai.sources,
            reponse=f"Indicateur « {nom} » créé ({formule}). Il est disponible "
            f"pour tous les utilisateurs. Valeur actuelle : {valeur}.",
        )

    def _memorise(self, cle: tuple, reponse: dict) -> None:
        self._cache[cle] = copy.deepcopy(dict(reponse, etapes=list(reponse["etapes"])))
        if len(self._cache) > 200:
            self._cache.popitem(last=False)
