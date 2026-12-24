import pandas as pd

from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.rag.corpus import build_corpus, catalogue_chunks, kpi_chunks, split_text
from onmt_assistant.semantic.layer import SemanticLayer


def test_split_text_respecte_la_taille():
    texte = "\n\n".join(f"Paragraphe {i} " + "mot " * 40 for i in range(10))
    morceaux = split_text(texte, max_chars=400, overlap=50)
    assert len(morceaux) > 1
    assert all(len(m) <= 400 + 50 + 2 for m in morceaux)


def test_split_text_paragraphe_trop_long():
    morceaux = split_text("x" * 2000, max_chars=500, overlap=100)
    assert len(morceaux) >= 4


def test_catalogue_contient_les_valeurs():
    layer = SemanticLayer.load()
    engine = QueryEngine(
        {
            "nuitees": pd.DataFrame(
                {
                    "date": pd.to_datetime(["2025-01-01"] * 2),
                    "destination": ["Marrakech", "Fes"],
                    "nuitees": [1, 2],
                    "taux_occupation": [1.0, 2.0],
                }
            )
        }
    )
    chunks = {c.meta["table"]: c for c in catalogue_chunks(layer, engine)}
    assert "Fes, Marrakech" in chunks["nuitees"].text
    assert chunks["nuitees"].source == "nuitees.qvd"
    assert set(chunks) == layer.allowed_tables()


def test_un_chunk_par_kpi():
    layer = SemanticLayer.load()
    chunks = kpi_chunks(layer)
    assert len(chunks) == len(layer.kpis)
    assert any(c.text.startswith("ATI") for c in chunks)


def test_documents_md(tmp_path):
    (tmp_path / "note.md").write_text("# Titre\n\nPremier paragraphe.\n\nSecond.", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(b"ignore")
    corpus = build_corpus(SemanticLayer.load(), docs_folder=tmp_path)
    docs = [c for c in corpus if c.kind == "document"]
    assert len(docs) == 1 and docs[0].source == "note.md"
    assert len({c.id for c in corpus}) == len(corpus)  # identifiants uniques
