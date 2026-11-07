# ONMT Conversational BI — Assistant IA de pilotage conversationnel sur Qlik Sense

> Assistant IA multilingue (FR/AR/Darija/EN/ES) pour interroger en langage naturel les données touristiques QVD de l'ONMT — text-to-SQL, garde-fous, monitoring des KPI.

**Statut : étape 0 — structure du projet.** Les modules de `src/` seront implémentés étape par étape.

Interroger les données touristiques de l'ONMT (QVD Finance, Commercial, Performance)
en langage naturel (FR / AR / Darija / EN / ES) et obtenir réponses chiffrées,
graphiques et notes stratégiques. Un agent de monitoring (batch) détecte les anomalies
sur les KPI chaque nuit.

## Architecture
- **Temps réel** : API FastAPI → orchestrateur (NLU → agent text-to-query → génération).
- **Batch** : `onmt-monitoring` planifié chaque nuit.
- **Hybride** : données QVD on-premise, LLM sur cloud souverain / GPU interne.

Voir `docs/architecture.md`.

## Démarrage
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
pytest                      # tests
uvicorn onmt_assistant.api.main:app --reload   # API sur http://localhost:8000/docs
```

## Structure
```
configs/        paramètres (settings.toml), couche sémantique, prompts
data/           raw (QVD, non versionnés), interim, processed, external
docs/           architecture et décisions
notebooks/      exploration (numérotés : 01_..., 02_...)
src/onmt_assistant/
  api/          service d'inférence FastAPI
  data/         lecture native des QVD
  semantic/     couche sémantique métier tourisme
  nlu/          détection de langue / Darija
  llm/          clients LLM (interface + implémentations)
  agent/        text-to-query + garde-fous SQL
  rag/          glossaire des KPI
  generation/   réponses, graphiques, notes
  monitoring/   agent batch de détection d'anomalies
tests/          tests unitaires (pytest)
```

## Conventions
- Code conforme PEP 8 (ruff), typage vérifié (mypy), hooks `pre-commit`.
- Branches : `main` protégée, `feature/<nom>`, merge via Pull Request + CI verte.
