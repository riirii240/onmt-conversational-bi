# ONMT Conversational BI â€” Assistant IA de pilotage conversationnel sur Qlik Sense

> Assistant IA multilingue (FR/AR/Darija/EN/ES) pour interroger en langage naturel les donnÃ©es touristiques QVD de l'ONMT â€” text-to-SQL, garde-fous, monitoring des KPI.

**Statut : Ã©tape 0 â€” structure du projet.** Les modules de `src/` seront implÃ©mentÃ©s Ã©tape par Ã©tape.

Interroger les donnÃ©es touristiques de l'ONMT (QVD Finance, Commercial, Performance)
en langage naturel (FR / AR / Darija / EN / ES) et obtenir rÃ©ponses chiffrÃ©es,
graphiques et notes stratÃ©giques. Un agent de monitoring (batch) dÃ©tecte les anomalies
sur les KPI chaque nuit.

## Architecture
- **Temps rÃ©el** : API FastAPI â†’ orchestrateur (NLU â†’ agent text-to-query â†’ gÃ©nÃ©ration).
- **Batch** : `onmt-monitoring` planifiÃ© chaque nuit.
- **Hybride** : donnÃ©es QVD on-premise, LLM sur cloud souverain / GPU interne.

Voir `docs/architecture.md`.

## DÃ©marrage
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
pytest                      # tests
uvicorn onmt_assistant.api.main:app --reload   # API sur http://localhost:8000/docs
```

## Structure
```
config/        paramÃ¨tres (settings.toml), couche sÃ©mantique, prompts
data/           raw (QVD, non versionnÃ©s), interim, processed, external
docs/           architecture et dÃ©cisions
notebooks/      exploration (numÃ©rotÃ©s : 01_..., 02_...)
src/onmt_assistant/
  api/          service d'infÃ©rence FastAPI
  data/         lecture native des QVD
  semantic/     couche sÃ©mantique mÃ©tier tourisme
  nlu/          dÃ©tection de langue / Darija
  llm/          clients LLM (interface + implÃ©mentations)
  agent/        text-to-query + garde-fous SQL
  rag/          glossaire des KPI
  generation/   rÃ©ponses, graphiques, notes
  monitoring/   agent batch de dÃ©tection d'anomalies
tests/          tests unitaires (pytest)
```

## Conventions
- Code conforme PEP 8 (ruff), typage vÃ©rifiÃ© (mypy), hooks `pre-commit`.
- Branches : `main` protÃ©gÃ©e, `feature/<nom>`, merge via Pull Request + CI verte.
