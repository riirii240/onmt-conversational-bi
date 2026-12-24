"""Tests de l'orchestrateur avec de faux outils : rapides, sans Ollama ni QVD."""

from types import SimpleNamespace

from onmt_assistant.agent.orchestrator import HORS_SUJET, Orchestrator, guess_chart

CLES = {"reponse", "langue", "agents", "etapes", "sql", "sources", "donnees", "graphique", "refus"}


class FakeRouter:
    def __init__(
        self,
        routage='{"outil": "sql", "agent": "marches"}',
        redaction="En 2025, 3 444 944 touristes français sont arrivés.",
    ):
        self.routage, self.redaction, self.taches = routage, redaction, []

    def run(self, tache, prompt, json_mode=False):
        self.taches.append(tache)
        return SimpleNamespace(text=self.routage if tache == "routing" else self.redaction)


class FakeSql:
    def __init__(self, refus=False):
        self.refus, self.questions = refus, []

    def run(self, question, profil="direction"):
        self.questions.append(question)
        if self.refus:
            return SimpleNamespace(
                refus=True,
                raison="aucune requête possible",
                etapes=[],
                donnees=[],
                sql="",
                sources=[],
            )
        return SimpleNamespace(
            refus=False,
            raison="",
            etapes=["SQL exécuté"],
            donnees=[{"total": 3444944}],
            sql="SELECT 1",
            sources=[{"qvd": "arrivees.qvd"}],
        )


class FakeRag:
    def __init__(self, refus=False):
        self.refus, self.appels = refus, 0

    def run(self, question, historique=None, consigne=""):
        self.appels += 1
        return SimpleNamespace(
            reponse="Le TCAM est le taux de croissance annuel moyen.",
            refus=self.refus,
            etapes=["RAG"],
            sources=[{"document": "semantic_layer.yaml"}],
        )


class FakeRewriter:
    def __init__(self):
        self.appels = 0

    def rewrite(self, question, anciennes):
        self.appels += 1
        return "Combien de touristes français sont arrivés en 2024 ?"


def orchestrateur(routage='{"outil": "sql", "agent": "marches"}', sql_refus=False, rag_refus=False):
    sql, rag, rewriter = FakeSql(sql_refus), FakeRag(rag_refus), FakeRewriter()
    orch = Orchestrator(FakeRouter(routage), sql, rag, rewriter)
    return orch, sql, rag, rewriter


def test_contrat_api_question_chiffree():
    orch, sql, _, _ = orchestrateur()
    r = orch.ask("Combien de touristes français sont arrivés en 2025 ?")
    assert set(r) == CLES
    assert "3 444 944" in r["reponse"] and not r["refus"]
    assert r["sql"] == "SELECT 1" and r["sources"][0]["qvd"] == "arrivees.qvd"


def test_definition_va_au_rag_meme_si_le_llm_dit_sql():
    orch, sql, rag, _ = orchestrateur('{"outil": "sql", "agent": "general"}')
    r = orch.ask("Que veut dire TCAM ?")
    assert rag.appels == 1 and sql.questions == []
    assert "TCAM" in r["reponse"]


def test_darija_detectee():
    orch, _, _, _ = orchestrateur()
    r = orch.ask("شحال من ليلة دازو السياح فمراكش ؟")
    assert r["langue"] == "darija"


def test_hors_sujet():
    orch, sql, rag, _ = orchestrateur('{"outil": "hors_sujet", "agent": "general"}')
    r = orch.ask("Donne-moi une recette de tajine")
    assert r["refus"] and r["reponse"] == HORS_SUJET["fr"]
    assert sql.questions == [] and rag.appels == 0


def test_refus_sql():
    orch, _, _, _ = orchestrateur(sql_refus=True)
    r = orch.ask("Combien de touristes en 2025 ?")
    assert r["refus"] and "aucune requête possible" in r["reponse"]


def test_routage_de_secours_si_json_invalide():
    orch, sql, _, _ = orchestrateur("ceci n'est pas du JSON")
    orch.ask("Combien de touristes en 2025 ?")
    assert sql.questions == ["Combien de touristes en 2025 ?"]


def test_memoire_question_de_suite():
    orch, sql, _, rewriter = orchestrateur()
    historique = [{"role": "user", "content": "Combien de touristes français en 2025 ?"}]
    orch.ask("et en 2024 ?", historique=historique)
    assert rewriter.appels == 1
    assert sql.questions == ["Combien de touristes français sont arrivés en 2024 ?"]


def test_pas_de_reformulation_sans_suite():
    orch, _, _, rewriter = orchestrateur()
    historique = [{"role": "user", "content": "Combien de touristes français en 2025 ?"}]
    orch.ask("Combien de nuitées à Marrakech en 2025 ?", historique=historique)
    assert rewriter.appels == 0


def test_both_repli_sur_le_rag_si_sql_impossible():
    orch, _, _, _ = orchestrateur('{"outil": "both", "agent": "general"}', sql_refus=True)
    r = orch.ask("Combien vaut le TCAM et que veut dire ce taux ?")
    assert not r["refus"] and "TCAM" in r["reponse"]


def test_guess_chart():
    assert guess_chart([{"total": 1}]) is None
    donnees = [{"mois": "2025-01", "total": 10}, {"mois": "2025-02", "total": 12}]
    assert guess_chart(donnees) == {"type": "line", "x": "mois", "y": "total"}
