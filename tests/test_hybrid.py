import pytest

from onmt_assistant.llm.clients import MockLLMClient
from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.rag.corpus import Chunk
from onmt_assistant.rag.embeddings import HashEmbedder
from onmt_assistant.rag.hybrid import BM25Index, HybridRetriever, rrf, tokenize
from onmt_assistant.rag.rewriter import QueryRewriter
from onmt_assistant.rag.vector_store import VectorStore

CHUNKS = [
    Chunk("ICME - Indice de Concentration du Marché Émetteur (Herfindahl).", "kpi", "kpi"),
    Chunk(
        "IDT - Indice de Diversification Touristique : inverse de la concentration.", "kpi", "kpi"
    ),
    Chunk(
        "Table nuitees : destinations Agadir, Fes, Marrakech, Tanger.", "nuitees.qvd", "catalogue"
    ),
]


def test_tokenize_sans_accents_ni_mots_vides():
    assert tokenize("Que veut dire l'ICME à Fès ?") == ["veut", "dire", "icme", "fes"]


def test_bm25_trouve_l_acronyme_exact():
    assert BM25Index(CHUNKS).search("Que veut dire ICME ?", k=1)[0][0].text.startswith("ICME")


def test_rrf_favorise_le_consensus():
    a, b, c = CHUNKS
    fusion = rrf([[(a, 1), (b, 1)], [(a, 1), (c, 1)]])
    assert fusion[0][0] == a  # premier dans les deux listes


@pytest.mark.parametrize("mode", ["vector", "bm25", "hybrid"])
def test_trois_modes(mode):
    store = VectorStore(HashEmbedder(), collection=f"hyb_{mode}")
    store.add(CHUNKS)
    res = HybridRetriever(store, CHUNKS, mode=mode).search("donnees sur Marrakech", k=2)
    assert res[0][0].source == "nuitees.qvd"


def test_mode_inconnu():
    with pytest.raises(ValueError):
        HybridRetriever(VectorStore(HashEmbedder(), collection="x"), CHUNKS, mode="magie")


def test_reecriture_utilise_le_petit_modele():
    llm = MockLLMClient("Y a-t-il des données sur Marrakech ?")
    rw = QueryRewriter(ModelRouter(llm, light_model="petit", heavy_model="grand"))
    assert rw.rewrite("واش كاين معطيات على مراكش ؟") == "Y a-t-il des données sur Marrakech ?"
    assert llm.calls[0]["model"] == "petit"


def test_pas_de_reecriture_si_inutile():
    llm = MockLLMClient("ne doit pas servir")
    rw = QueryRewriter(ModelRouter(llm, "petit", "grand"))
    assert rw.rewrite("Que veut dire ICME ?") == "Que veut dire ICME ?"
    assert llm.calls == []  # aucun appel au LLM : plus rapide


def test_reecriture_avec_historique():
    llm = MockLLMClient("Combien de touristes français en 2024 ?")
    rw = QueryRewriter(ModelRouter(llm, "petit", "grand"))
    assert rw.rewrite("et l'année d'avant ?", ["Touristes français en 2025 ?"]).endswith("2024 ?")


@pytest.mark.parametrize("sortie", ["   ", "Je reformule en gardant les acronymes...", "x" * 500])
def test_garde_fou_sortie_incoherente(sortie):
    rw = QueryRewriter(ModelRouter(MockLLMClient(sortie), "petit", "grand"))
    assert rw.rewrite("chhal dyal ATI ?") == "chhal dyal ATI ?"
