"""Job « training » du TP intégrateur : détection d'anomalies sur les KPI + MLflow + seuil.

Usage : python scripts/train_anomaly.py [--seuil-f1 0.70] [--taux 0.03] [--seed 42]

1. charge les séries mensuelles depuis les QVD ;
2. injecte des anomalies connues (pour pouvoir mesurer précision / rappel / F1) ;
3. entraîne et compare z-score et IsolationForest, chaque essai est enregistré dans MLflow ;
4. si le meilleur F1 est sous le seuil -> code de sortie 1 (le job CI échoue) ;
   sinon le meilleur modèle est sauvegardé dans models/model.joblib.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import joblib
import mlflow

from onmt_assistant.config import PROJECT_ROOT
from onmt_assistant.data.query_engine import QueryEngine
from onmt_assistant.models.anomaly import (
    FEATURES,
    IsolationForestDetector,
    ZScoreDetector,
    add_features,
    evaluate,
    inject_anomalies,
    load_series,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seuil-f1", type=float, default=0.70)
    parser.add_argument("--taux", type=float, default=0.03)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--qvd-dir", type=Path, default=PROJECT_ROOT / "data" / "raw")
    parser.add_argument("--sortie", type=Path, default=PROJECT_ROOT / "models" / "model.joblib")
    args = parser.parse_args(argv)

    engine = QueryEngine.from_qvd_dir(args.qvd_dir, max_rows=100_000)
    data = add_features(inject_anomalies(load_series(engine), args.taux, args.seed))
    y = data["anomalie"].to_numpy()
    print(f"{len(data)} points, {data['serie'].nunique()} séries, {int(y.sum())} anomalies")

    base = (PROJECT_ROOT / "mlflow.db").as_posix()  # MLflow 3 : base SQLite (plus de ./mlruns)
    uri = os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{base}")
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("onmt-anomalies-kpi")

    candidats = [
        ZScoreDetector(seuil=3.5),
        IsolationForestDetector(contamination=args.taux, seed=args.seed),
    ]
    resultats = []
    for det in candidats:
        with mlflow.start_run(run_name=det.nom):
            det.fit(data)
            metriques = evaluate(y, det.predict(data))
            mlflow.log_params(
                {
                    "methode": det.nom,
                    "taux_anomalies": args.taux,
                    "seed": args.seed,
                    "n_points": len(data),
                    **det.params(),
                }
            )
            mlflow.log_metrics(metriques)
        resultats.append((metriques["f1"], det, metriques))
        print(
            f"  {det.nom:<17} precision={metriques['precision']:.3f} "
            f"recall={metriques['recall']:.3f} f1={metriques['f1']:.3f}"
        )

    f1, meilleur, metriques = max(resultats, key=lambda r: r[0])
    if f1 < args.seuil_f1:
        print(f"ÉCHEC : meilleur F1 = {f1:.3f} < seuil {args.seuil_f1} -> modèle refusé")
        return 1

    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"detecteur": meilleur, "features": FEATURES, "metriques": metriques}, args.sortie)
    with mlflow.start_run(run_name=f"meilleur_{meilleur.nom}"):
        mlflow.log_params({"methode": meilleur.nom, "seuil_f1": args.seuil_f1})
        mlflow.log_metrics(metriques)
        mlflow.log_artifact(str(args.sortie))
        mlflow.set_tag("statut", "valide")
    print(f"OK : {meilleur.nom} retenu (F1 = {f1:.3f}), sauvegardé dans {args.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
