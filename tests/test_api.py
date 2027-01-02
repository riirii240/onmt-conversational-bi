import json

import pytest
from fastapi.testclient import TestClient

from onmt_assistant.api import main


@pytest.fixture
def journal(tmp_path, monkeypatch):
    chemin = tmp_path / "audit.jsonl"
    monkeypatch.setenv("ONMT_AUDIT_PATH", str(chemin))
    return chemin


@pytest.fixture
def client(journal, monkeypatch):
    monkeypatch.setenv("ONMT_AGENT", "mock")  # pas d'Ollama pendant les tests
    return TestClient(main.app)


def lire(journal):
    return [json.loads(ligne) for ligne in journal.read_text(encoding="utf-8").splitlines()]


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_chat_json_et_audit(client, journal):
    r = client.post(
        "/chat", json={"question": "Touristes français ?", "utilisateur": "taha", "stream": False}
    )
    assert r.status_code == 200
    assert r.json()["sources"][0]["qvd"] == "arrivees.qvd"
    [ligne] = lire(journal)
    assert ligne["utilisateur"] == "taha"
    assert ligne["qvd"] == ["arrivees.qvd"]
    assert ligne["sql"].startswith("SELECT")


def test_chat_streaming(client):
    r = client.post("/chat", json={"question": "Touristes français ?"})
    assert r.headers["content-type"].startswith("text/event-stream")
    blocs = r.text.strip().split("\n\n")
    assert blocs[0].startswith("event: etape")
    assert blocs[-1].startswith("event: fin")
    mots = [json.loads(b.split("data: ")[1]) for b in blocs if b.startswith("event: token")]
    fin = json.loads(blocs[-1].split("data: ")[1])
    assert "".join(mots).strip() == fin["reponse"]


def test_question_vide_refusee(client):
    assert client.post("/chat", json={"question": ""}).status_code == 422


def test_erreur_agent_journalisee(client, journal, monkeypatch):
    def panne(*args, **kwargs):
        raise RuntimeError("LLM injoignable")

    monkeypatch.setattr(main, "ask", panne)
    question = {"question": "test", "stream": False}
    assert client.post("/chat", json=question).status_code == 500
    flux = client.post("/chat", json={"question": "test"})  # en streaming : événement erreur
    assert "event: erreur" in flux.text
    assert all("LLM injoignable" in ligne["erreur"] for ligne in lire(journal))


def test_page_web(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_source_documentaire_du_rag(client, journal, monkeypatch):
    reponse_rag = {
        "reponse": "Le TCAM est le taux de croissance annuel moyen.",
        "langue": "fr",
        "agents": ["Agent Connaissances"],
        "etapes": ["RAG"],
        "sources": [{"document": "semantic_layer.yaml", "type": "kpi", "kpi": "tcam"}],
    }
    monkeypatch.setattr(main, "ask", lambda *a, **k: reponse_rag)
    r = client.post("/chat", json={"question": "Que veut dire TCAM ?", "stream": False})
    assert r.status_code == 200
    assert r.json()["sources"][0]["kpi"] == "tcam"
    assert lire(journal)[0]["documents"] == ["semantic_layer.yaml"]


def test_mode_mock_par_variable(monkeypatch):
    monkeypatch.setenv("ONMT_AGENT", "mock")
    assert main.ask("test")["sources"][0]["qvd"] == "arrivees.qvd"


def test_metrics_prometheus(client):
    client.post("/chat", json={"question": "Touristes français ?", "stream": False})
    texte = client.get("/metrics").text
    assert "http_requests_total" in texte
    assert 'onmt_questions_total{agent="Agent Marchés",langue="fr",refus="false"}' in texte
    assert "onmt_reponse_secondes_bucket" in texte


def test_endpoints_alertes_et_audit(client, journal, tmp_path, monkeypatch):
    monkeypatch.setenv("ONMT_ALERTES_PATH", str(tmp_path / "alertes.json"))
    assert client.get("/alertes").json()["nb_alertes"] == 0
    client.post("/chat", json={"question": "Touristes français ?", "stream": False})
    verification = client.get("/audit/verification").json()
    assert verification["valide"] and verification["lignes"] == 1


def test_rapports_et_csv(client, tmp_path, monkeypatch):
    from cryptography.fernet import Fernet

    from onmt_assistant.data.query_engine import QueryEngine
    from onmt_assistant.generation import report
    from tests.test_generation import donnees

    monkeypatch.setenv("ONMT_RAPPORTS_DIR", str(tmp_path / "rapports"))
    monkeypatch.setenv("ONMT_CLE_RAPPORTS", Fernet.generate_key().decode())
    engine = QueryEngine(donnees())
    monkeypatch.setattr(main, "moteur", lambda: engine)
    secret = report.generer(engine, "direction", "dg", 2025)
    assert client.get("/rapports?profil=analyste").json() == []
    assert client.get(f"/rapports/{secret['id']}?profil=analyste").status_code == 403
    assert client.get(f"/rapports/{secret['id']}?profil=direction").status_code == 200
    assert client.get("/rapports/inconnu?profil=direction").status_code == 404
    email = client.get(f"/rapports/{secret['id']}/email?profil=direction")
    assert email.headers["content-type"].startswith("message/rfc822")
    assert client.get(f"/rapports/{secret['id']}/email?profil=analyste").status_code == 403
    modif = client.post(
        f"/rapports/{secret['id']}/modifier",
        json={"profil": "direction", "instruction": "retire le budget"},
    )
    assert modif.json()["version"] == 2
    csv = client.post(
        "/sources/csv", json={"contenu": "date,marche,arrivees\n2025-01-01,France,1\n"}
    )
    assert csv.json()["table"] == "arrivees"
    assert client.post("/sources/csv", json={"contenu": "x,y\n1,2\n1,2"}).status_code == 422


def test_bandeau_kpis(client, tmp_path, monkeypatch):
    from onmt_assistant.data.query_engine import QueryEngine
    from tests.test_generation import donnees

    monkeypatch.setenv("ONMT_ALERTES_PATH", str(tmp_path / "alertes.json"))
    engine = QueryEngine(donnees())
    monkeypatch.setattr(main, "moteur", lambda: engine)
    r = client.get("/kpis?profil=analyste").json()
    cles = [c["cle"] for c in r["cartes"]]
    assert cles[0] == "arrivees" and cles[-1] == "alertes"
    arrivees = r["cartes"][0]
    assert arrivees["valeur"] > 0 and len(arrivees["serie"]) == 12 and arrivees["source"]
    assert cles[0] == "nuitees"  # EXP partie 11 : assertion volontairement fausse
