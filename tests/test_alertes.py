import json

import numpy as np
import pandas as pd

from onmt_assistant.api import audit
from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.monitoring import job
from onmt_assistant.monitoring.anomaly import detecter_alertes, gravite


def series(baisse: float | None = None) -> pd.DataFrame:
    """36 mois saisonniers avec tendance et bruit de 2 % ; baisse optionnelle au dernier mois."""
    rng = np.random.default_rng(0)
    dates = pd.date_range("2023-01-01", periods=36, freq="MS")
    lignes = []
    for serie in ["arrivees_Allemagne", "nuitees_Agadir"]:
        for i, d in enumerate(dates):
            valeur = 1000 * (1 + 0.4 * np.sin(2 * np.pi * d.month / 12)) * (1 + 0.012 * i)
            valeur *= 1 + rng.normal(0, 0.02)
            if baisse and serie == "arrivees_Allemagne" and i == 35:
                valeur *= 1 - baisse
            lignes.append({"serie": serie, "date": d, "valeur": valeur})
    return pd.DataFrame(lignes)


def tables(s: pd.DataFrame) -> dict[str, pd.DataFrame]:
    parts = s["serie"].str.partition("_")
    arrivees = pd.DataFrame({"date": s["date"], "marche": parts[2], "arrivees": s["valeur"]})
    nuitees = pd.DataFrame({"date": s["date"], "destination": parts[2], "nuitees": s["valeur"]})
    return {"arrivees": arrivees[parts[0] == "arrivees"], "nuitees": nuitees[parts[0] == "nuitees"]}


def test_pas_d_alerte_sur_des_donnees_normales():
    assert detecter_alertes(series()) == []


def test_baisse_de_20_pourcent_detectee():
    [alerte] = detecter_alertes(series(baisse=0.20))
    assert alerte["serie"] == "arrivees_Allemagne" and alerte["date"] == "2025-12"
    assert alerte["agent"] == "Agent Marchés" and alerte["qvd"] == "arrivees.qvd"
    assert alerte["variation"] < -0.15 and alerte["message"].startswith("Baisse de")


def test_gravite():
    assert gravite(-0.35) == "critique"
    assert gravite(0.22) == "élevée"
    assert gravite(-0.16) == "modérée"


def test_job_ecrit_et_relit_les_alertes(tmp_path, monkeypatch):
    monkeypatch.setenv("ONMT_ALERTES_PATH", str(tmp_path / "alertes.json"))
    rapport = job.executer(QueryEngine(tables(series(baisse=0.25))), seuil=0.15)
    assert rapport["nb_alertes"] == 1
    assert job.lire_alertes()["alertes"][0]["dimension"] == "Allemagne"


def test_lire_alertes_sans_fichier(tmp_path, monkeypatch):
    monkeypatch.setenv("ONMT_ALERTES_PATH", str(tmp_path / "absent.json"))
    assert job.lire_alertes()["nb_alertes"] == 0


def test_signature_qvd_change_quand_un_fichier_change(tmp_path):
    (tmp_path / "a.qvd").write_bytes(b"x")
    avant = job.signature_qvd(tmp_path)
    (tmp_path / "a.qvd").write_bytes(b"xy")
    assert job.signature_qvd(tmp_path) != avant


def test_rechargement_des_tables():
    engine = QueryEngine({"t": pd.DataFrame({"v": [1]})})
    engine.remplacer_tables({"t": pd.DataFrame({"v": [1, 2, 3]})})
    assert engine.run("SELECT COUNT(*) AS n FROM t")["n"][0] == 3


def test_audit_chaine_et_detection_d_alteration(tmp_path, monkeypatch):
    chemin = tmp_path / "audit.jsonl"
    monkeypatch.setenv("ONMT_AUDIT_PATH", str(chemin))
    audit.journaliser("rihab", "direction", "q1", {"agents": ["Agent Marchés"], "etapes": ["a"]})
    audit.journaliser("taha", "analyste", "q2", {"refus": True})
    assert audit.verifier_journal(chemin)["valide"]
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    falsifiee = json.loads(lignes[0])
    falsifiee["utilisateur"] = "pirate"
    chemin.write_text(json.dumps(falsifiee) + "\n" + lignes[1] + "\n", encoding="utf-8")
    assert audit.verifier_journal(chemin)["premiere_alteration"] == 1
