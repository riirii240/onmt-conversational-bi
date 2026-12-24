import json

import httpx
import pytest

from onmt_assistant.llm.clients import MockLLMClient, OllamaClient
from onmt_assistant.llm.router import ModelRouter


def fake_ollama(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": []})
    body = json.loads(request.content)
    return httpx.Response(
        200,
        json={
            "message": {"role": "assistant", "content": f"réponse de {body['model']}"},
            "prompt_eval_count": 12,
            "eval_count": 5,
        },
    )


@pytest.fixture
def ollama():
    return OllamaClient(default_model="qwen2.5:7b", transport=httpx.MockTransport(fake_ollama))


def test_ollama_chat(ollama):
    rep = ollama.complete("Bonjour", system="Tu es un analyste")
    assert rep.text == "réponse de qwen2.5:7b"
    assert rep.tokens_in == 12 and rep.tokens_out == 5
    assert rep.latency_s >= 0


def test_ollama_disponible(ollama):
    assert ollama.is_available()


def test_mock_reponses_dans_l_ordre():
    llm = MockLLMClient(["un", "deux"])
    assert llm.complete("a").text == "un"
    assert llm.complete("b").text == "deux"
    assert llm.complete("c").text == "deux"  # la dernière réponse est répétée
    assert len(llm.calls) == 3


@pytest.mark.parametrize(
    "tache, modele",
    [
        ("routing", "qwen2.5:3b"),
        ("language", "qwen2.5:3b"),
        ("sql", "qwen2.5:7b"),
        ("report", "qwen2.5:7b"),
    ],
)
def test_routeur_multi_modeles(tache, modele):
    llm = MockLLMClient()
    router = ModelRouter(llm, light_model="qwen2.5:3b", heavy_model="qwen2.5:7b")
    router.run(tache, "question")
    assert llm.calls[0]["model"] == modele
