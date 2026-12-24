from pathlib import Path

import pytest

from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.semantic.layer import SemanticLayer

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"


@pytest.fixture
def layer():
    return SemanticLayer.load()


def test_les_5_tables_sont_decrites(layer):
    assert layer.allowed_tables() == {
        "arrivees",
        "nuitees",
        "recettes",
        "engagements",
        "partenariats_aeriens",
    }


def test_colonnes_et_table_inconnue(layer):
    assert layer.columns("nuitees") == ["date", "destination", "nuitees", "taux_occupation"]
    with pytest.raises(KeyError):
        layer.columns("salaires")


def test_schema_prompt_contient_tables_et_colonnes(layer):
    texte = layer.schema_prompt()
    assert "Table arrivees" in texte
    assert "taux_occupation" in texte


def test_les_kpi_ont_une_definition(layer):
    assert {"ati", "tcam", "icme", "mre"} <= set(layer.kpis)
    for code, info in layer.kpis.items():
        assert info["nom"].strip(), code
        assert info["definition"].strip(), code


def test_check_against_detecte_les_ecarts(layer):
    faux_moteur = {"arrivees": ["date", "marche"]}  # colonne et tables manquantes
    problemes = layer.check_against(faux_moteur)
    assert "colonne absente : arrivees.arrivees" in problemes
    assert "table absente du moteur : nuitees" in problemes


@pytest.mark.skipif(
    not RAW_DIR.exists() or not any(RAW_DIR.glob("*.qvd")), reason="données de démo non générées"
)
def test_fiche_coherente_avec_les_vraies_donnees(layer):
    engine = QueryEngine.from_qvd_dir(RAW_DIR)
    vraies_tables = {t: list(engine.describe(t)) for t in engine.list_tables()}
    assert layer.check_against(vraies_tables) == []
