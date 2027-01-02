# ONMT Conversational BI — Assistant IA de pilotage du tourisme

Assistant conversationnel multilingue (français, arabe, darija, anglais, espagnol) qui interroge
en langage naturel les données touristiques **QVD** de l'Office National Marocain du Tourisme,
calcule les indicateurs sur les fichiers eux-mêmes (jamais inventés), explique son raisonnement
et publie des **alertes proactives** sur les KPI.

Projet du cours *Déploiement des systèmes intelligents* (EMSI Marrakech), réalisé par
**Rihab Zitouni** (cœur IA, qualité, entraînement) et **Taha Hakim** (API, DevOps, supervision),
en réponse au cahier des charges ONMT **AO DA/15/26** et au TP intégrateur MLOps.

> Les QVD fournis sont des **données de démonstration** calibrées sur les ordres de grandeur
> publics de l'Observatoire du Tourisme (`scripts/generate_demo_data.py`), pas les données
> réelles de l'ONMT.

## Ce que fait l'assistant

| Capacité | Exemple |
|---|---|
| Chiffres exacts calculés sur les QVD | « Combien de touristes français sont arrivés en 2025 ? » → 3 444 944 |
| Classements, comparaisons, évolutions (avec graphique) | « Top 5 des marchés émetteurs en 2025 » |
| Définitions des KPI (RAG) | « Que veut dire TCAM ? » |
| Analyses avec pistes d'action | « Analyse les arrivées des MRE en 2025 et donne des recommandations » |
| Darija et arabe | « شحال من ليلة دازو السياح فمراكش ؟ » → 38 620 190 nuitées |
| Mémoire de conversation | « et en 2024 ? » |
| Refus plutôt qu'invention | questions hors sujet ou données absentes |
| Cloisonnement par profil | le profil *analyste* ne voit pas le budget |
| Alertes proactives (sans question) | « Baisse de 20,4 % des arrivées (Allemagne) en décembre 2025 » |

## Architecture

```
Page web (chat, raisonnement, graphiques, alertes)
        │  Server-Sent Events
API FastAPI ── /chat · /alertes · /metrics · /health · /audit/verification
        │
Orchestrateur multi-agents ── langue → routage (règles + LLM) → cloisonnement
        ├── Outil SQL : texte → SQL (qwen2.5:7b) → garde-fous sqlglot → DuckDB sur les QVD
        ├── Outil RAG : ChromaDB + BM25 (bge-m3) sur le catalogue QVD, les KPI et les documents
        └── Rédaction : chiffres clés calculés en Python, contrôle anti-hallucination
Agent de surveillance (thread, toutes les 60 s) ── reload QVD → détection d'anomalies → alertes
Journal d'audit chaîné SHA-256 (data/interim/audit.jsonl)
```

LLM **local** avec Ollama (souveraineté, exigence 22) : `qwen2.5:3b` (routage, reformulation),
`qwen2.5:7b` (SQL, rédaction), `bge-m3` (embeddings). Détails : `docs/architecture.md`.

## Démarrage

```bash
python -m venv .venv
.venv\Scripts\activate                 # Windows  (Linux/Mac : source .venv/bin/activate)
pip install -r requirements-dev.txt
python scripts/generate_demo_data.py   # QVD de démonstration dans data/raw/
python scripts/build_index.py          # index RAG (data/index/)
ollama pull qwen2.5:3b && ollama pull qwen2.5:7b && ollama pull bge-m3
python scripts/run_api.py              # http://127.0.0.1:8000
```

Sans Ollama : `ONMT_AGENT=mock python scripts/run_api.py` (réponses fictives, pour la CI et Azure).

## Démonstration des alertes proactives (exigences 3 et 9)

```bash
python scripts/injecter_anomalie.py --cle Allemagne --mois 2025-12 --facteur 0.85
# en moins de 60 s : l'API recharge le QVD modifié et l'alerte apparaît dans la page
python scripts/injecter_anomalie.py --restaurer
```

## Qualité et MLOps

| Étape | Outil | Critère |
|---|---|---|
| Qualité | Ruff + Black (100 colonnes) | aucune erreur |
| Tests | Pytest + couverture | ≥ 80 % |
| Analyse | SonarCloud | Quality Gate verte |
| Entraînement | `scripts/train_anomaly.py` + MLflow | F1 ≥ 0,70 (z-score 1,00 ; IsolationForest 0,98) |
| Performance | JMeter (`performance/`) | erreurs ≤ 1 %, P95 ≤ 500 ms |
| Déploiement | Azure App Service (OIDC) + smoke tests | `/health`, `/metrics`, `/chat` |
| Supervision | Prometheus + Grafana (`monitoring/`) | 11 panneaux, 3 alertes |

Pipeline : `.github/workflows/ci-cd.yml` (quality → tests → sonarqube → training →
performance → deploy). Guides : `docs/azure.md`, `docs/monitoring.md`.

## Structure

```
config/            settings.toml, couche sémantique (tables + KPI), prompts
data/              raw (QVD), index (RAG), interim (audit, alertes) — non versionnés
docs/              architecture, Azure, supervision, corpus RAG
monitoring/        Prometheus + Grafana préconfigurés
performance/       plan JMeter + validation
scripts/           données de démo, index, entraînement, API, démonstrations
src/onmt_assistant/
  agent/           orchestrateur, outil SQL, garde-fous, fabrique
  api/             FastAPI, audit chaîné, métriques, schémas
  data/            lecture native QVD, moteur DuckDB
  llm/             clients Ollama / mock, routeur multi-modèles
  models/          détection d'anomalies (entraînement MLflow)
  monitoring/      agent de surveillance et alertes
  nlu/             détection de langue (darija compris)
  rag/             corpus, embeddings, recherche hybride, reformulation
  semantic/        couche sémantique métier tourisme
  web/static/      page de chat
tests/             tests unitaires (pytest)
```

## Limites assumées (prototype académique)

Modèle 7B local au lieu d'un 70B sur GPU souverain, pas de Whisper ni d'application mobile,
pas de SSO, hébergement de démonstration sur Azure (en mode mock) au lieu d'un datacenter
marocain, pas d'API OMT en direct, et 15 KPI OMT implémentés sur les 21 cités. La matrice de
conformité au CPS détaille chaque exigence.
