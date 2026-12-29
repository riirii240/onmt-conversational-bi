import json

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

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


def compteur(nom, **labels):
    """Valeur actuelle d'une métrique Prometheus (0 si elle n'existe pas encore)."""
    return REGISTRY.get_sample_value(nom, labels) or 0.0


def test_metrics_http(client):
    client.get("/health")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "text/plain" in r.headers["content-type"]
    assert 'http_requests_total{handler="/health"' in r.text


def test_metrics_questions_json_et_streaming(client):
    labels = {"agent": "Agent Marchés", "langue": "fr", "refus": "false"}
    avant = compteur("onmt_questions_total", **labels)
    client.post("/chat", json={"question": "Touristes français ?", "stream": False})
    client.post("/chat", json={"question": "Touristes français ?", "stream": True})
    assert compteur("onmt_questions_total", **labels) == avant + 2


def test_metrics_erreur_json(client, monkeypatch):
    def plante(*args, **kwargs):
        raise RuntimeError("panne")

    monkeypatch.setattr(main, "ask", plante)
    avant = compteur("onmt_erreurs_agent_total")
    r = client.post("/chat", json={"question": "x", "stream": False})
    assert r.status_code == 500
    assert compteur("onmt_erreurs_agent_total") == avant + 1


def test_metrics_erreur_streaming(client, monkeypatch):
    def plante(*args, **kwargs):
        raise RuntimeError("panne")

    monkeypatch.setattr(main, "ask", plante)
    avant = compteur("onmt_erreurs_agent_total")
    r = client.post("/chat", json={"question": "x", "stream": True})
    assert "event: erreur" in r.text
    assert compteur("onmt_erreurs_agent_total") == avant + 1
