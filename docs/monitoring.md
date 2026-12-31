# Supervision : Prometheus et Grafana

Ce document explique comment lancer la supervision de l'API en local, ce que
montrent le tableau de bord et les alertes, et les résultats obtenus lors des
essais du 30 décembre 2026.

## Principe

1. L'API FastAPI expose ses mesures sur `/metrics` (format Prometheus).
2. Prometheus lit `/metrics` toutes les 5 secondes et garde l'historique.
3. Grafana affiche ces mesures dans un tableau de bord et évalue des règles
   d'alerte toutes les 30 secondes.

Mesures disponibles :

- techniques (bibliothèque `prometheus-fastapi-instrumentator`) :
  `http_requests_total` et `http_request_duration_seconds` ;
- métier : `onmt_questions_total{agent,langue,refus}`,
  `onmt_erreurs_agent_total` et `onmt_reponse_secondes`.

## Lancer la supervision en local

Prérequis : Docker Desktop démarré.

```bash
# 1. API (agent simulé, sans LLM)
ONMT_AGENT=mock uvicorn onmt_assistant.api.main:app --host 0.0.0.0 --port 8000

# 2. Prometheus + Grafana (dans un autre terminal, à la racine du projet)
docker compose -f monitoring/docker-compose.yml up -d
```

| Service | Adresse | Remarque |
|---|---|---|
| API | http://localhost:8000/metrics | mesures brutes |
| Prometheus | http://localhost:9090/targets | la cible `onmt-api` doit être UP |
| Grafana | http://localhost:3000 | compte local par défaut du fichier compose |

Le tableau de bord et les règles d'alerte sont chargés automatiquement
(provisioning) depuis `monitoring/grafana/`.

## Générer de la charge

```bash
~/apache-jmeter-5.6.3/bin/jmeter -n -t performance/test.jmx \
  -l /tmp/results.jtl -Jusers=50 -Jloops=800
python performance/check_results.py /tmp/results.jtl
```

`check_results.py` lit deux seuils dans l'environnement : `MAX_ERROR_RATE`
(1 % par défaut) et `MAX_P95_MS` (500 ms par défaut). Il se termine avec le
code 1 si un seuil est dépassé, ce qui bloque le déploiement dans la CI.

## Alertes

| Règle | Condition | Durée avant déclenchement |
|---|---|---|
| Cible indisponible | `max(up{job=~"onmt-api.*"}) < 1` | 1 min |
| Latence élevée | P95 > 500 ms | 2 min |
| Erreurs serveur | taux d'erreurs 5xx > 5 % | 2 min |

Note : le P95 de Grafana est une estimation interpolée à partir des classes
de durée de Prometheus (0,1 s / 0,5 s / 1 s). Le P95 de JMeter est exact.

## Résultats des essais (30 décembre 2026)

| Essai | Résultat |
|---|---|
| Prometheus | cible `onmt-api` UP, lecture en 31 ms |
| JMeter, 1 500 requêtes | 0 % d'erreurs, 296 requêtes/s, temps moyen 2 ms |
| JMeter, 40 000 requêtes | 0 % d'erreurs, P95 = 180 ms, environ 500 requêtes/s |
| Cohérence des mesures | Grafana affiche 41 500 questions = 1 500 + 40 000 : aucune requête perdue |
| Seuil JMeter trop strict | avec `MAX_P95_MS=1`, `check_results.py` répond « ÉCHEC » et code de sortie 1 |
| Arrêt de l'API | l'alerte « Cible indisponible » passe à Pending puis Firing ; le tableau de bord affiche HORS LIGNE |

## Limites connues

- Le panneau « Mémoire du processus » est vide sur macOS : les métriques
  `process_*` n'existent que sous Linux.
- Les essais utilisent l'agent simulé (`ONMT_AGENT=mock`) : ils mesurent
  l'API et pas le temps d'un vrai modèle de langage.
- Pour superviser l'application Azure, il faut activer dans
  `monitoring/prometheus.yml` le bloc `onmt-api-azure` (actuellement en
  commentaire) en y mettant l'adresse de l'application.