import pytest

from onmt_assistant.agent.guardrails import (
    UnsafeQueryError,
    tables_for_profile,
    validate_sql,
)

MODULES = {
    "arrivees": "performance",
    "nuitees": "performance",
    "engagements": "finance",
    "partenariats_aeriens": "commercial",
}
TOUTES = set(MODULES)


def test_select_valide_avec_filtres():
    q = validate_sql("SELECT SUM(arrivees) FROM arrivees WHERE marche = 'France'", TOUTES)
    assert q.tables == ["arrivees"]
    assert "France" in q.filtres


def test_jointure_et_cte_autorisees():
    sql = (
        "WITH t AS (SELECT date, SUM(arrivees) a FROM arrivees GROUP BY date) "
        "SELECT * FROM t JOIN nuitees n ON t.date = n.date"
    )
    assert validate_sql(sql, TOUTES).tables == ["arrivees", "nuitees"]


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE arrivees",
        "DELETE FROM arrivees",
        "UPDATE arrivees SET arrivees = 0",
        "INSERT INTO arrivees VALUES (1, 2, 3)",
        "SELECT 1; DROP TABLE arrivees",
        "SELECT * FROM salaires",
        "ceci n'est pas du SQL (",
    ],
)
def test_requetes_dangereuses_refusees(sql):
    with pytest.raises(UnsafeQueryError):
        validate_sql(sql, TOUTES)


def test_cloisonnement_finance():
    autorisees = tables_for_profile("analyste", MODULES)
    assert "engagements" not in autorisees
    with pytest.raises(UnsafeQueryError, match="engagements"):
        validate_sql("SELECT SUM(montant_mad) FROM engagements", autorisees)


def test_direction_voit_tout():
    assert tables_for_profile("direction", MODULES) == TOUTES


def test_profil_inconnu():
    with pytest.raises(UnsafeQueryError):
        tables_for_profile("pirate", MODULES)
