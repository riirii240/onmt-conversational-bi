# Architecture

Utilisateurs → Interfaces (chat web, extension Qlik Sense) → Passerelle API (SSO, RBAC, audit)
→ Orchestrateur IA [NLU → Agent text-to-query (+ couche sémantique, RAG glossaire) → Génération]
→ Moteur de requêtes (lecture native QVD) → Données QVD on-premise.

Service LLM : cloud souverain / GPU interne, reçoit la question et le schéma, jamais les données brutes.
Agent de monitoring : batch nocturne, détection d'anomalies sur les KPI.
LLMOps transverse : qualité des réponses, latence, coûts, versions des prompts et modèles.

## Décisions
| Décision | Choix | Raison |
|---|---|---|
| Architecture | Temps réel + batch | chat interactif ; QVD rechargés périodiquement |
| Environnement | Hybride | données stratégiques on-premise ; LLM servi à part |
| Calculs | Exécutés par le moteur, jamais par le LLM | éviter les hallucinations sur les chiffres |
