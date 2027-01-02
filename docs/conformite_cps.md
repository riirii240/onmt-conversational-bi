# Matrice de conformité — CPS ONMT (AO DA/15/26)

Projet académique **ONMT Conversational BI** (EMSI Marrakech, cours *Déploiement des systèmes intelligents*).
Cette matrice reprend chaque exigence fonctionnelle du CPS (§4) et les principales exigences
techniques (§5), avec le statut réel de notre prototype, l'endroit où elle est réalisée, le test
automatique qui la vérifie et la preuve à montrer en démonstration.

**Légende :** ✅ réalisée · 🟡 partielle (limite indiquée) · ❌ non réalisée / hors périmètre du projet.

> Les données utilisées sont des **QVD de démonstration** générés par `scripts/generate_demo_data.py`
> (aucune donnée réelle de l'ONMT). Les chiffres du benchmark pays sont des données publiques sourcées.

## Synthèse

| Module | ✅ | 🟡 | ❌ |
|---|---|---|---|
| A — QVD & interface conversationnelle (1-7) | 6 | 1 | 0 |
| B — Multi-agents (8-11) | 2 | 2 | 0 |
| C — Couche sémantique (12-16) | 1 | 3 | 0 |
| D — Rapports & notes (17-21) | 2 | 2 | 1 |
| E — Sécurité & souveraineté (22-26) | 3 | 2 | 0 |
| **Total (25 exigences, la n° 14 n'existe pas dans le CPS)** | **14** | **10** | **1** |

## Module A — Connectivité QVD & interface conversationnelle

| N° | Exigence | Statut | Réalisation | Test | Preuve / limite |
|---|---|---|---|---|---|
| 1 | Lecture native des QVD, schéma auto-découvert, croisement | ✅ | `data/qvd_reader.py` (pyqvd) → `data/query_engine.py` (DuckDB) ; tables et colonnes découvertes au chargement | `test_qvd_reader.py`, `test_query_engine.py` | Chargement des QVD au démarrage de l'API, bien en dessous de 2 min sur les données de démo |
| 2 | Chaque réponse cite le QVD source et les filtres | ✅ | `agent/sql_tool.py` (tables + filtres extraits par sqlglot), affichés dans les pastilles « sources » | `test_sql_tool.py`, `test_orchestrator.py` | Capture d'une réponse : `arrivees.qvd · année 2025 …` |
| 3 | Synchronisation incrémentale (< 5 min) | ✅ | `monitoring/job.py` : signature des QVD vérifiée toutes les 60 s (`intervalle_s`), `QueryEngine.recharger()` | `test_alertes.py` | Modifier un QVD → pris en compte à la vérification suivante (≤ 60 s) |
| 4 | Le chat est le mode d'interaction principal | ✅ | Interface chat-first (`web/static`), chiffres, comparaisons, BCG, notes, KPI, CSV : tout via le chat | `test_orchestrator.py`, `test_api.py` | Démo complète sans ouvrir Qlik Sense |
| 5 | Contexte des échanges (50+) | 🟡 | Historique de 100 messages (`app.js`), résolution de « ce marché / cette ville » (`orchestrator.memoire_conversation`) | `test_orchestrator.py` | Limite : les références temporelles complexes (« ce trimestre ») dépendent du LLM 3B |
| 6 | Multilingue FR / arabe / darija / EN / ES | ✅ | `nlu/language.py` + reformulation par qwen2.5:3b | `test_language.py` | « شحال من ليلة دازو السياح فمراكش ؟ » → nuitées de Marrakech |
| 7 | Raisonnement visible, étape par étape | ✅ | Streaming SSE des étapes (`EtapesLive`), bascule « Afficher le raisonnement » | `test_api.py` | Capture de la fenêtre de raisonnement |

## Module B — Architecture multi-agents

| N° | Exigence | Statut | Réalisation | Test | Preuve / limite |
|---|---|---|---|---|---|
| 8 | Agents spécialisés et collaboration autonome | ✅ | Agents Marchés, Saisonnalité, Budget, Connectivité, Territorial, Connaissances, COMEX ; chaîne de collaboration `monitoring/collaboration.py` (détection → Budget → Connectivité → COMEX) | `test_generation.py::test_collaboration_des_agents_et_cloisonnement` | Capture : alerte Allemagne −20,4 % avec le constat de chaque agent |
| 9 | Monitoring proactif 24/7 en PUSH + paramétrage des alertes | 🟡 | Thread de surveillance dans l'API, détection des écarts à l'attendu (tendance + saisonnalité), panneau d'alertes, notification, métrique `onmt_alertes_actives` | `test_alertes.py` | Injection −15 % (`scripts/injecter_anomalie.py`) détectée en ≤ 60 s. Limite : le seuil se règle dans `config/settings.toml`, pas encore dans une page de paramétrage |
| 10 | Exécution autonome multi-étapes jusqu'à l'envoi d'e-mail | 🟡 | `orchestrator._dossier_multi_etapes` : collecte QVD → KPI → BCG → note classée → e-mail `.eml` avec la note jointe | `test_orchestrator.py::test_dossier_multi_etapes_depuis_le_chat`, `test_generation.py::test_courriel_pret_a_envoyer` | Limite : l'e-mail est prêt à envoyer ; l'envoi réel nécessite le serveur SMTP de l'ONMT |
| 11 | Injection de sources CSV et vérification croisée | ✅ | `data/croisement.py`, `POST /sources/csv`, lien « Injecter une source CSV » | `test_api.py::test_rapports_et_csv` | CSV avec Allemagne −18 % → ligne divergente signalée, Chine signalée comme nouvelle |

## Module C — Couche sémantique tourisme

| N° | Exigence | Statut | Réalisation | Test | Preuve / limite |
|---|---|---|---|---|---|
| 12 | KPIs OMT / WTTC / WEF calculés sans paramétrage | 🟡 | `config/semantic_layer.yaml`, `generation/indicateurs.py` : ATI, TCA, TCAM, TRP, DMS, DMT, DMN, ICME (Herfindahl), CGT (Gini), ISM… | `test_semantic_layer.py`, `test_glossary.py` | Limite : RevPAR, PMD, CT-PIB, TTCI, SVM, SFE, ECT, VR demandent des données absentes des QVD de démo → l'assistant refuse et l'explique (exigence 26) |
| 13 | Matrice BCG, Valeur-Volume, diagnostic Butler | 🟡 | `generation/matrices.py` : BCG marchés et destinations, phase de Butler, nuage de points | `test_generation.py` | Graphique instantané. Limite : la matrice Valeur-Volume n'est pas un livrable séparé |
| 15 | Benchmark pays (QVD + OMT/WTTC) | 🟡 | `generation/benchmark.py`, `config/benchmark_externe.yaml` (chiffres 2024 publics, source citée à chaque ligne) | `test_generation.py::test_benchmark_pays_donnees_externes_sourcees` | Maroc 4ᵉ sur 6, réponse en 0,4 s. Limite : 2 indicateurs (arrivées, croissance) au lieu de 10+ |
| 16 | Nouveau KPI défini en langage naturel, persistant | ✅ | `semantic/kpis_perso.py` (stocké, rechargé au démarrage via `factory.py`) | `test_orchestrator.py` | « Crée un indicateur China Readiness = … » puis réutilisation après redémarrage |

## Module D — Génération de rapports et notes

| N° | Exigence | Statut | Réalisation | Test | Preuve / limite |
|---|---|---|---|---|---|
| 17 | Note structurée depuis une seule instruction | 🟡 | `generation/report.py` : résumé exécutif, diagnostic, marchés, saisonnalité, territoires, alertes, budget, connectivité, recommandations ; sources QVD citées | `test_generation.py` | Limite : note de quelques pages (pas 15) et pas de section « Scénarios » |
| 18 | Prose professionnelle et recommandations actionnables | 🟡 | Recommandations rédigées par qwen2.5:7b, avec règles de repli si le LLM échoue | `test_generation.py` | Limite : qualité d'un modèle 7B local, génération ≈ 60-75 s |
| 19 | Livrables adaptés à l'audience | ✅ | `AUDIENCES` : Ministre (synthétique), DG (opérationnel), CRT régional (territorial), OMT (international) | `test_generation.py` | Même donnée, 3 audiences : sections et ton différents |
| 20 | Itération conversationnelle sans régénération | ✅ | `report.modifier` : ajout/retrait de section, changement d'audience, traduction ; versionnage (v1, v2…) | `test_generation.py` | 5 modifications successives, numéro de version incrémenté |
| 21 | Présentation PDF brandée de 25 slides | ❌ | Non réalisé : la note est produite en HTML imprimable, pas en deck de slides | — | Hors du périmètre retenu pour le projet académique |

## Module E — Sécurité, étanchéité et souveraineté

| N° | Exigence | Statut | Réalisation | Test | Preuve / limite |
|---|---|---|---|---|---|
| 22 | Infrastructure souveraine (LLM hébergés au Maroc) | 🟡 | Tous les modèles tournent en local (Ollama : qwen2.5 3B/7B, bge-m3) : aucune donnée n'est envoyée à un service externe | — | Limite : le déploiement Azure (`rg-onmt`) sert à la démonstration CI/CD en mode mock, sans données ni LLM ; une production ONMT utiliserait un datacenter marocain |
| 23 | Étanchéité entre modules, y compris entre agents | ✅ | `agent/guardrails.py` (profil → modules, SQL validé par sqlglot) ; `collaboration.filtrer_pour` recalcule la synthèse COMEX par profil ; filtrage serveur sur `/alertes` et `/alertes/analyser` | `test_guardrails.py`, `test_generation.py::test_collaboration_des_agents_et_cloisonnement` | Profil Analyste : chaîne Marchés → COMEX, « causes réservées aux profils habilités ». 2 fuites trouvées en test manuel puis corrigées |
| 24 | Rapports chiffrés, classifiés, accès granulaire | ✅ | `generation/stockage.py` : chiffrement Fernet, classification Public / Interne / Confidentiel / Secret, habilitation par profil, identifiants en liste blanche | `test_api.py::test_rapports_et_csv`, `test_generation.py::test_charger_refuse_les_chemins_hors_du_dossier` | Analyste : note absente de la liste et 403 sur l'accès direct |
| 25 | Piste d'audit immuable | 🟡 | `api/audit.py` : journal chaîné SHA-256 (question, réponse, agents, QVD, raisonnement, utilisateur, horodatage), `GET /audit/verification` | `test_api.py::test_endpoints_alertes_et_audit` | Limite : pas de journal réel sur 30 jours (projet de démonstration) |
| 26 | Refuser plutôt qu'inventer | ✅ | Garde-fous SQL + réponse de refus explicite quand la donnée n'existe pas dans les QVD | `test_orchestrator_rules.py`, `test_guardrails.py` | Question sur une donnée absente → refus avec explication |

## Exigences techniques (§5) — écarts assumés

| Exigence CPS | Notre choix | Justification |
|---|---|---|
| Frontend React / Next.js, WebSocket | HTML/CSS/JS sans framework, streaming **SSE** | Interface légère servie par FastAPI ; SSE suffit pour un flux serveur → client |
| Application mobile | Page web **responsive** (seuil 760 px) | Pas d'application native dans le périmètre |
| SSO / SAML / OAuth2 | Profil choisi dans l'interface | Authentification hors périmètre du TP |
| LLM 70B fine-tuné sur GPU | qwen2.5 3B / 7B via Ollama, sur CPU/GPU portable | Contrainte matérielle du projet étudiant |
| Whisper (voix) | Non réalisé | Hors périmètre |
| Génération PDF brandée | Note HTML imprimable en PDF depuis le navigateur | Voir exigence 21 |
| Monitoring de la plateforme | Prometheus + Grafana, métriques HTTP et métier | Réalisé (voir `docs/monitoring.md`) |
| CI/CD, qualité | GitHub Actions : Ruff, Black, Pytest (≥ 80 % de couverture), SonarCloud Quality Gate, JMeter, déploiement Azure | Réalisé |

*Dernière mise à jour : 2 janvier 2027.*
