import pandas as pd
import pytest
from cryptography.fernet import Fernet

from onmt_assistant.data.croisement import verifier_csv
from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.generation import matrices, report, stockage
from onmt_assistant.semantic import kpis_perso

MARCHES = {"MRE": 900, "France": 350, "Espagne": 200, "Chine": 20}
VILLES = {"Marrakech": 1500, "Agadir": 900, "Fes": 200}


def donnees() -> dict[str, pd.DataFrame]:
    dates = pd.date_range("2024-01-01", periods=24, freq="MS")
    arr, nui, rec, eng, sie = [], [], [], [], []
    for i, d in enumerate(dates):
        croissance = 1 + 0.01 * i
        arr += [
            {
                "date": d,
                "marche": m,
                "arrivees": int(v * croissance * (1.3 if m == "Espagne" and d.year == 2025 else 1)),
            }
            for m, v in MARCHES.items()
        ]
        nui += [
            {"date": d, "destination": c, "nuitees": int(v * croissance), "taux_occupation": 55.0}
            for c, v in VILLES.items()
        ]
        rec.append({"date": d, "recettes_mad": 1_000_000 * croissance})
        eng.append({"date": d, "rubrique": "Promotion digitale", "montant_mad": 50_000})
        sie.append({"date": d, "compagnie": "Ryanair", "route": "Paris-Marrakech", "sieges": 9000})
    return {
        "arrivees": pd.DataFrame(arr),
        "nuitees": pd.DataFrame(nui),
        "recettes": pd.DataFrame(rec),
        "engagements": pd.DataFrame(eng),
        "partenariats_aeriens": pd.DataFrame(sie),
    }


@pytest.fixture
def engine():
    return QueryEngine(donnees())


@pytest.fixture(autouse=True)
def espace(tmp_path, monkeypatch):
    monkeypatch.setenv("ONMT_RAPPORTS_DIR", str(tmp_path / "rapports"))
    monkeypatch.setenv("ONMT_CLE_RAPPORTS", Fernet.generate_key().decode())
    monkeypatch.setenv("ONMT_KPIS_PATH", str(tmp_path / "kpis.json"))


def test_matrice_bcg(engine):
    m = matrices.matrice_bcg(engine, "marches", 2025)
    espagne = next(d for d in m["donnees"] if d["cle"] == "Espagne")
    assert espagne["croissance_pct"] > 30 and espagne["phase_butler"] == "Développement"
    assert m["graphique"]["type"] == "scatter"
    assert "Vedettes" in matrices.resume_bcg(m) or "Dilemmes" in matrices.resume_bcg(m)
    assert matrices.matrice_bcg(engine, "destinations")["axe"] == "destinations"


def test_matrice_exige_deux_annees():
    seul = donnees()
    seul["arrivees"] = seul["arrivees"][seul["arrivees"]["date"].dt.year == 2025]
    with pytest.raises(ValueError):
        matrices.matrice_bcg(QueryEngine(seul), "marches")


def test_phases_et_quadrants():
    assert matrices.phase_butler(-0.05) == "Déclin" and matrices.phase_butler(0.0) == "Stagnation"
    assert matrices.quadrant(0.5, 0.2, 0.25, 0.1) == "Vedette"
    assert matrices.quadrant(0.1, -0.1, 0.25, 0.1) == "Poids mort"


def test_note_dg_direction_confidentielle_avec_budget(engine):
    r = report.generer(engine, "direction", "dg", 2025)
    cles = [s["cle"] for s in r["sections"]]
    assert {"budget", "connectivite", "recommandations"} <= set(cles)
    assert r["classification"] == "Confidentiel" and r["domaines"] == ["commercial", "finance"]
    assert "Arrivées totales" in r["sections"][0]["puces"][0]


def test_cloisonnement_des_notes(engine):
    report.generer(engine, "direction", "dg", 2025)
    publique = report.generer(engine, "analyste", "omt", 2025)
    assert [n["id"] for n in stockage.lister("analyste")] == [publique["id"]]
    assert len(stockage.lister("direction")) == 2
    assert report.modifier(publique, "ajoute le budget", engine, "analyste").startswith("Refus")


def test_modification_sans_regeneration(engine):
    r = report.generer(engine, "direction", "ministre", 2025)
    assert "ajoutée" in report.modifier(r, "ajoute la connectivité aérienne", engine, "direction")
    assert "retirée" in report.modifier(r, "retire la connectivité", engine, "direction")
    assert report.modifier(r, "adapte pour la direction générale", engine, "direction").endswith(
        "dg"
    )
    assert stockage.charger(r["id"])["version"] == 4
    assert "non comprise" in report.modifier(r, "blabla", engine, "direction")


def test_note_chiffree_et_html(engine):
    r = report.generer(engine, "direction", "regional", 2025, destination="Agadir")
    brut = (stockage.dossier() / f"{r['id']}.bin").read_bytes()
    assert b"Agadir" not in brut  # chiffré au repos
    html = report.rendre_html(r)
    assert "Agadir" in html and "<table>" in html and r["classification"] in html
    assert "Note générée" in report.resume_chat(r)


def test_verification_croisee_csv(engine):
    csv = "date,marche,arrivees\n2025-01-01,France,100\n2026-03-01,Chine,5\n"
    r = verifier_csv(csv, engine)
    assert r["table"] == "arrivees" and len(r["divergentes"]) == 1 and len(r["nouvelles"]) == 1
    with pytest.raises(ValueError):
        verifier_csv("a,b\n1,2\n", engine)


def test_kpi_defini_en_langage_naturel():
    nom, formule = kpis_perso.detecter_definition(
        "Crée un indicateur China Readiness = chinois / total"
    )
    assert nom == "China Readiness" and formule == "chinois / total"
    assert kpis_perso.detecter_definition("Combien de touristes ?") is None
    code, _ = kpis_perso.ajouter(nom, formule)
    assert code == "china_readiness" and "china_readiness" in kpis_perso.appliquer({})
