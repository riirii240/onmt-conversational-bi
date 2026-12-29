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
def client(journal):
    return TestClient(main.app)


def lire(journal):
    return [json.loads(ligne) for ligne in journal.read_text(encoding="utf-8").splitlines()]


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_chat_json_et_audit(client, journal):
    r = client.post("/chat", json={"question": "Touristes français ?", "utilisateur": "taha",
                                   "stream": False})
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
    def panne(*args):
        raise RuntimeError("LLM injoignable")

    monkeypatch.setattr(main, "ask", panne)
    assert client.post("/chat", json={"question": "test"}).status_code == 500
    assert "LLM injoignable" in lire(journal)[0]["erreur"]



def test_page_web(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200

def test_metrics(client):
    client.get("/health")
    client.get("/inexistant")
    page = client.get("/metrics")
    assert page.status_code == 200
    assert "text/plain" in page.headers["content-type"]
    assert 'chemin="/health"' in page.text
    assert 'chemin="inconnu"' in page.text
    assert "onmt_http_request_duration_seconds_bucket" in page.text