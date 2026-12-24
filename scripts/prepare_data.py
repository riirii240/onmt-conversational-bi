"""Pipeline raw -> processed : lit les QVD, les nettoie, écrit des Parquet.

Usage :  python scripts/prepare_data.py
"""

from pathlib import Path

from onmt_assistant.data.query_engine import QueryEngine

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    engine = QueryEngine.from_qvd_dir(ROOT / "data" / "raw")
    for path in engine.export_parquet(ROOT / "data" / "processed"):
        print(f"OK  {path.name}")
    print("\nTop 3 destinations (nuitées cumulées) :")
    print(
        engine.run(
            "SELECT destination, SUM(nuitees) AS total FROM nuitees "
            "GROUP BY destination ORDER BY total DESC LIMIT 3"
        )
    )
