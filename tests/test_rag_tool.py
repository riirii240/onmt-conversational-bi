from onmt_assistant.llm.clients import MockLLMClient
from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.rag.corpus import Chunk
from onmt_assistant.rag.rag_tool import PHRASE_REFUS, RagTool
from onmt_assistant.rag.rewriter import QueryRewriter

PASSAGES = [
    Chunk(
        "ICME - Indice de Concentration du Marché Émetteur.",
        "semantic_layer.yaml",
        "kpi",
        {"kpi": "icme"},
    ),
    Chunk(
        "Le module Finance contient les engagements.", "contexte_onmt.md", "document", {"page": 1}
    ),
]


class FakeRetriever:
    def __init__(self, chunks):
        self.chunks = chunks
        self.requetes = []

    def search(self, query, k=5):
        self.requetes.append(query)
        return [(c, 0.9) for c in self.chunks[:k]]


def make(reponses, chunks=PASSAGES, rewriter=None):
    llm = MockLLMClient(reponses)
    retriever = FakeRetriever(chunks)
    return RagTool(ModelRouter(llm, "petit", "grand"), retriever, rewriter), llm, retriever


def test_reponse_avec_citation():
    tool, llm, _ = make("L'ICME mesure la concentration des marchés émetteurs [1].")
    res = tool.run("Que veut dire ICME ?")
    assert not res.refus
    assert res.sources == [{"document": "semantic_layer.yaml", "type": "kpi", "kpi": "icme"}]
    assert len(res.contextes) == 2
    assert llm.calls[0]["model"] == "grand"
    prompt = llm.calls[0]["messages"][-1]["content"]
    assert "[1] (source : semantic_layer.yaml)" in prompt


def test_sans_citation_on_cite_tous_les_passages():
    tool, _, _ = make("Une réponse sans numéro.")
    assert len(tool.run("Question ?").sources) == 2


def test_refus_si_information_absente():
    tool, _, _ = make(PHRASE_REFUS)
    res = tool.run("Quel temps fait-il à Paris ?")
    assert res.refus and res.sources == []


def test_refus_si_aucun_passage():
    tool, llm, _ = make("ne doit pas être appelé", chunks=[])
    res = tool.run("Question ?")
    assert res.refus and llm.calls == []


def test_la_reformulation_sert_a_la_recherche():
    llm_rw = MockLLMClient("Y a-t-il des données sur Fes ?")
    rewriter = QueryRewriter(ModelRouter(llm_rw, "petit", "grand"))
    tool, _, retriever = make("Oui [2].", rewriter=rewriter)
    res = tool.run("واش كاين شي معطيات على فاس ؟")
    assert retriever.requetes == ["Y a-t-il des données sur Fes ?"]
    assert any("reformulée" in e for e in res.etapes)
