"""Démo de l'outil Text-to-SQL avec le vrai LLM local (Ollama).

Usage :  python scripts/demo_sql.py
"""
from pathlib import Path

from onmt_assistant.agent.sql_tool import SqlTool
from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.llm.clients import OllamaClient
from onmt_assistant.llm.router import ModelRouter
from onmt_assistant.rag.glossary import Glossary
from onmt_assistant.semantic.layer import SemanticLayer

ROOT = Path(__file__).resolve().parents[1]

QUESTIONS = [
    ("direction", "Quelle ville marocaine accueille le plus de nuitées touristiques ?"),
    ("direction", "Combien de touristes français sont arrivés en 2025 ?"),
    ("direction", "chhal dyal ATI f 2024 ?"),
    ("analyste", "Quel est le budget engagé en promotion digitale ?"),
    ("direction", "Quel est le salaire du directeur de l'ONMT ?"),
]

if __name__ == "__main__":
    layer = SemanticLayer.load()
    router = ModelRouter(OllamaClient(), light_model="qwen2.5:3b", heavy_model="qwen2.5:7b")
    tool = SqlTool(router, layer, Glossary(layer.kpis),
                   QueryEngine.from_qvd_dir(ROOT / "data" / "raw"))
    for profil, question in QUESTIONS:
        print("=" * 70, f"\n[{profil}] {question}")
        res = tool.run(question, profil=profil)
        for etape in res.etapes:
            print("  -", etape)
        if res.refus:
            print("  REFUS :", res.raison)
        else:
            print("  SQL     :", res.sql)
            print("  Sources :", res.sources)
            print("  Données :", res.donnees[:3])