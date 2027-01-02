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


# ---------- salutations, cache, analyse ----------
class FakeSqlMois(FakeSql):
    def run(self, question, profil="direction"):
        self.questions.append(question)
        return SimpleNamespace(
            refus=False,
            raison="",
            etapes=["SQL exécuté"],
            donnees=[
                {"mois": "2025-01", "total_arrivees": 548287},
                {"mois": "2025-08", "total_arrivees": 1197559},
            ],
            sql="SELECT 1",
            sources=[{"qvd": "arrivees.qvd", "filtres": "marche = 'MRE'"}],
        )


def test_salutation_sans_appel_au_llm():
    orch, sql, rag, _ = orchestrateur()
    r = orch.ask("Bonjour")
    assert "ONMT" in r["reponse"] and r["agents"] == []
    assert sql.questions == [] and rag.appels == 0 and orch.router.taches == []


def test_cache_question_deja_posee():
    orch, sql, _, _ = orchestrateur()
    premiere = orch.ask("Combien de touristes français sont arrivés en 2025 ?")
    seconde = orch.ask("Combien de touristes français sont arrivés en 2025 ?")
    assert len(sql.questions) == 1
    assert seconde["reponse"] == premiere["reponse"]
    assert any("cache" in e for e in seconde["etapes"])


def test_reponse_directe_sans_llm():
    orch, _, _, _ = orchestrateur()
    r = orch.ask("Combien de touristes français sont arrivés en 2025 ?")
    assert r["reponse"].startswith("Résultat : 3 444 944")
    assert "report" not in orch.router.taches


def test_analyse_chiffres_calcules_et_controle():
    router = FakeRouter(redaction="Lecture : pic en août, total de 3 092 297.\nPistes d'action :")
    sql = FakeSqlMois()
    orch = Orchestrator(router, sql, FakeRag(), FakeRewriter())
    r = orch.ask("Analyse les arrivées des MRE en 2025 et donne des recommandations")
    assert sql.questions[0].startswith("Évolution mensuelle")
    assert r["reponse"].startswith("Constat (calculé) :")
    assert "1 745 846" in r["reponse"]  # total calculé en Python
    assert "3 092 297" not in r["reponse"]  # chiffre inventé retiré
    assert any("retirée" in e for e in r["etapes"])


def test_etapes_diffusees_en_direct():
    orch, _, _, _ = orchestrateur()
    recues = []
    orch.ask("Combien de touristes en 2025 ?", on_etape=recues.append)
    assert recues and recues[0].startswith("Langue détectée")


# ---------- outils métier appelés depuis le chat (BCG, notes, KPI) ----------
def orchestrateur_avec_donnees(tmp_path, monkeypatch):
    from cryptography.fernet import Fernet

    from onmt_assistant.data.query_engine import QueryEngine
    from tests.test_generation import donnees

    monkeypatch.setenv("ONMT_RAPPORTS_DIR", str(tmp_path / "rapports"))
    monkeypatch.setenv("ONMT_CLE_RAPPORTS", Fernet.generate_key().decode())
    monkeypatch.setenv("ONMT_KPIS_PATH", str(tmp_path / "kpis.json"))
    monkeypatch.setenv("ONMT_ALERTES_PATH", str(tmp_path / "alertes.json"))
    sql = FakeSql()
    sql.engine = QueryEngine(donnees())
    return (
        Orchestrator(FakeRouter(redaction="- Renforcer le marché espagnol."), sql, FakeRag()),
        sql,
    )


def test_matrice_bcg_depuis_le_chat(tmp_path, monkeypatch):
    orch, _ = orchestrateur_avec_donnees(tmp_path, monkeypatch)
    r = orch.ask("Positionne les marchés émetteurs sur la matrice BCG 2025")
    assert r["graphique"]["type"] == "scatter" and "Matrice BCG" in r["reponse"]
    assert orch.ask("Matrice BCG des destinations")["agents"] == ["Agent Territorial"]


def test_note_puis_modification_depuis_le_chat(tmp_path, monkeypatch):
    orch, _ = orchestrateur_avec_donnees(tmp_path, monkeypatch)
    r = orch.ask("Prépare une note pour Mme la Ministre sur 2025")
    assert r["lien"]["classification"] == "Confidentiel" and "Note générée" in r["reponse"]
    suite = orch.ask("Ajoute la connectivité aérienne à la note")
    assert "ajoutée" in suite["reponse"] and suite["lien"]["id"] == r["lien"]["id"]


def test_kpi_cree_depuis_le_chat(tmp_path, monkeypatch):
    orch, sql = orchestrateur_avec_donnees(tmp_path, monkeypatch)
    r = orch.ask("Crée un indicateur China Readiness = arrivées chinoises / total x 100")
    assert "créé" in r["reponse"] and "3 444 944" in r["reponse"]
    assert "China Readiness" in sql.questions[0]


def test_dossier_multi_etapes_depuis_le_chat(tmp_path, monkeypatch):
    orch, _ = orchestrateur_avec_donnees(tmp_path, monkeypatch)
    r = orch.ask("Prépare le benchmarking performance et budget pour la réunion du COMEX 2025")
    etapes = [e for e in r["etapes"] if e.startswith("Étape")]
    assert len(etapes) == 5 and r["lien"]["email"].endswith("profil=direction")
    assert r["graphique"]["type"] == "scatter" and "5 étapes" in r["reponse"]
    analyste = orch.ask("Prépare le dossier pour la réunion du COMEX 2025", profil="analyste")
    assert not any(s["qvd"] == "engagements.qvd" for s in analyste["sources"])
