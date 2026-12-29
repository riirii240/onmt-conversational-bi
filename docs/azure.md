# Déploiement sur Azure App Service (TP intégrateur, partie 6)

L'API est déployée par le job `deploy` de `.github/workflows/ci-cd.yml`, uniquement après un push
sur `main` dont les 5 jobs précédents ont réussi. Sur Azure, l'assistant tourne en **mode mock**
(`ONMT_AGENT=mock`) : un App Service n'a ni GPU ni Ollama. Le vrai LLM reste local (exigence 22
du CPS : souveraineté). Toute la chaîne MLOps (tests, qualité, entraînement, charge, déploiement,
surveillance) est en revanche identique.

## 1. Créer l'App Service (portail Azure, compte Azure for Students)
1. Portail Azure → **Créer une ressource** → **Application web**.
2. Groupe de ressources : `rg-onmt` · Nom : `onmt-assistant-<vos initiales>` (unique)
   · Publier : **Code** · Pile d'exécution : **Python 3.11** · Système : **Linux**
   · Région : **France Central** · Plan : **Gratuit F1** (ou B1).
3. **Vérifier + créer**.

## 2. Configurer l'application
Application web → **Paramètres** → **Variables d'environnement** :

| Nom | Valeur |
|---|---|
| `SCM_DO_BUILD_DURING_DEPLOYMENT` | `true` |
| `ONMT_AGENT` | `mock` |

**Configuration** → **Paramètres généraux** → **Commande de démarrage** :
```
python -m uvicorn onmt_assistant.api.main:app --host 0.0.0.0 --port 8000
```

## 3. Connexion GitHub ↔ Azure sans mot de passe (OIDC)
1. **Microsoft Entra ID** → **Inscriptions d'applications** → **Nouvelle inscription** :
   `github-onmt-deploy`. Noter l'**ID d'application (client)** et l'**ID de l'annuaire (locataire)**.
2. Dans cette inscription → **Certificats et secrets** → **Informations d'identification
   fédérées** → **Ajouter** → scénario **GitHub Actions** :
   organisation `riirii240`, dépôt `onmt-conversational-bi`, entité **Branche**, branche `main`.
3. **Abonnements** → votre abonnement → noter l'**ID d'abonnement** → **Contrôle d'accès (IAM)**
   → **Ajouter une attribution de rôle** → rôle **Contributeur** → membre `github-onmt-deploy`.

## 4. Secrets et variables GitHub
Dépôt → **Settings** → **Secrets and variables** → **Actions** :

| Type | Nom | Valeur |
|---|---|---|
| Secret | `AZURE_CLIENT_ID` | ID d'application (client) |
| Secret | `AZURE_TENANT_ID` | ID de l'annuaire (locataire) |
| Secret | `AZURE_SUBSCRIPTION_ID` | ID d'abonnement |
| Variable | `AZURE_WEBAPP_NAME` | `onmt-assistant-<vos initiales>` |
| Variable | `AZURE_WEBAPP_URL` | `https://onmt-assistant-<vos initiales>.azurewebsites.net` |

Tant que `AZURE_WEBAPP_NAME` n'existe pas, le job `deploy` est ignoré (les 5 autres tournent).

## 5. Vérifier
Après un push sur `main` : onglet **Actions** → les 6 jobs verts, puis ouvrir
`https://<app>.azurewebsites.net/health`, `/metrics` et la page d'accueil `/`.
