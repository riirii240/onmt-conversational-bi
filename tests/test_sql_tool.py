import pandas as pd
import pytest

from onmt_assistant.agent.sql_tool import SqlTool, extract_sql
from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.llm.clients import MockLLMClient
from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.rag.glossary import Glossary
from onmt_assistant.semantic.layer import SemanticLayer


@pytest.fixture
def engine():
    return QueryEngine(
        {
            "nuitees": pd.DataFrame(
                {
                    "date": pd.to_datetime(["2025-01-01", "2025-01-01", "2025-02-01"]),
                    "destination": ["Marrakech", "Casablanca", "Marrakech"],
                    "nuitees": [500, 200, 700],
                    "taux_occupation": [60.0, 50.0, 65.0],
                }
            ),
            "engagements": pd.DataFrame(
                {
                    "date": pd.to_datetime(["2025-01-01"]),
                    "rubrique": ["Promotion digitale"],
                    "montant_mad": [1000],
                }
            ),
        }
    )


def make_tool(engine, reponses):
    layer = SemanticLayer.load()
    llm = MockLLMClient(reponses)
    router = ModelRouter(llm, light_model="petit", heavy_model="grand")
    return SqlTool(router, layer, Glossary(layer.kpis), engine), llm


def test_extract_sql():
    assert extract_sql("Voici :\n```sql\nSELECT 1;\n```") == "SELECT 1"
    assert extract_sql("SELECT 2") == "SELECT 2"


def test_question_chiffree(engine):
    sql = (
        "SELECT destination, SUM(nuitees) AS total FROM nuitees "
        "GROUP BY destination ORDER BY total DESC LIMIT 1"
    )
    tool, llm = make_tool(engine, sql)
    res = tool.run("Quelle ville a le plus de nuitées ?")
    assert not res.refus
    assert res.donnees[0]["destination"] == "Marrakech"
    assert res.donnees[0]["total"] == 1200
    assert res.sources == [{"qvd": "nuitees.qvd", "filtres": "aucun"}]
    assert llm.calls[0]["model"] == "grand"  # le SQL utilise le gros modèle


def test_filtres_cites(engine):
    tool, _ = make_tool(
        engine, "SELECT SUM(nuitees) AS total FROM nuitees " "WHERE destination = 'Marrakech'"
    )
    res = tool.run("Nuitées à Marrakech ?")
    assert "Marrakech" in res.sources[0]["filtres"]


def test_auto_correction(engine):
    tool, llm = make_tool(
        engine,
        ["SELECT ville FROM nuitees", "SELECT destination FROM nuitees"],  # colonne inexistante
    )  # version corrigée
    res = tool.run("Liste des villes")
    assert not res.refus
    assert len(llm.calls) == 2
    assert any("auto-correction" in e for e in res.etapes)


def test_refus_si_impossible(engine):
    tool, _ = make_tool(engine, "IMPOSSIBLE")
    res = tool.run("Quel est le salaire du directeur ?")
    assert res.refus and "ne peut pas" in res.raison


def test_refus_si_aucune_donnee(engine):
    tool, _ = make_tool(engine, "SELECT * FROM nuitees WHERE destination = 'Paris'")
    assert tool.run("Nuitées à Paris ?").refus


def test_cloisonnement_profil_analyste(engine):
    tool, llm = make_tool(engine, "SELECT SUM(montant_mad) FROM engagements")
    res = tool.run("Budget de promotion ?", profil="analyste")
    assert res.refus and "engagements" in res.raison
    assert len(llm.calls) == 1  # pas de nouvel essai sur un refus d'accès
    assert "engagements" not in llm.calls[0]["messages"][-1]["content"].split("Question")[0]


def test_ecriture_jamais_executee(engine):
    tool, _ = make_tool(engine, "DROP TABLE nuitees")
    assert tool.run("supprime tout").refus
    assert len(engine.run("SELECT * FROM nuitees")) == 3  # la table existe toujours


def test_tables_utiles_reduit_le_schema():
    autorisees = {"arrivees", "nuitees", "engagements"}
    assert SqlTool.tables_utiles("Nuitées à Marrakech en 2025", autorisees) == {"nuitees"}
    assert SqlTool.tables_utiles("Budget de promotion", autorisees) == {"engagements"}
    assert SqlTool.tables_utiles("Donne-moi un chiffre", autorisees) == autorisees
