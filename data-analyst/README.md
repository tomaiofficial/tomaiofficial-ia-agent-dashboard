# data-analyst

Agent conversationnel d'analyse de données, construit avec le [Mistral Agents SDK](https://docs.mistral.ai/studio/agents/overview). Le code de l'agent est dans `main.py`.

Vous partagez un lien vers un fichier CSV de votre Google Drive, puis vous posez des questions en langage naturel. L'agent récupère le fichier via le connecteur `google_drive_mcp` (agissant en votre nom), le charge avec des outils fixes et répond avec des chiffres calculés réellement sur vos données. Aucune exécution de code arbitraire : pas de sandbox, uniquement les quatre outils ci-dessous.

## Outils

| Outil | Rôle |
| --- | --- |
| `load_csv` | Charge le contenu d'un CSV et retourne un `dataset_id` à réutiliser dans la conversation. |
| `describe_columns` | Décrit les colonnes : type, valeurs non nulles, exemples, extrema numériques. |
| `filter_rows` | Filtre les lignes selon une condition (`eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `contains`). |
| `aggregate_by_group` | Calcule `count`, `sum`, `avg`, `min` ou `max` par groupe de valeurs. |

Les jeux de données chargés sont conservés en mémoire dans le worker (5 maximum, avec éviction du plus ancien). La session Mistral conserve l'historique de la conversation : le `dataset_id` et les résultats restent disponibles pour les questions de suivi.

## Développement

```bash
uv run python -m unittest discover -s tests -v   # tests des outils
uv run agents info                               # vérifie la définition de l'agent
```

Pour discuter avec l'agent en local, définissez `MISTRAL_API_KEY` dans `.env` (clé depuis la page [API keys](https://console.mistral.ai/api-keys) de Studio) puis :

```bash
uv run --env-file .env agents chat
```

`.env` est git-ignoré : ne le committez jamais.

## Déploiement

L'agent est déployé en déploiement géré Mistral depuis le commit poussé :

```bash
uv run --env-file .env agents deploy
```

Prérequis : le connecteur `google_drive_mcp` connecté avec votre compte Google dans [Studio](https://console.mistral.ai/build/connectors), le connecteur GitHub activé sur votre compte Mistral, et la GitHub App Mistral installée sur ce dépôt.

Une fois déployé, discutez avec l'agent par son nom :

```bash
uv run agents chat data-analyst
```
