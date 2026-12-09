# Comment marche ai-news-mcp (pour Loth)

> But : pouvoir expliquer et réparer chaque ligne seul, devant un client, sans l'aide d'une IA.

## L'idée en une phrase

Un serveur MCP est un petit programme qui dit à Claude : « voici 4 outils, voici à quoi ils servent, voici les
arguments qu'ils prennent ». Claude choisit l'outil, le serveur l'exécute et renvoie du JSON, et Claude rédige la
réponse. Ici, les outils lisent l'archive de ta veille IA. Aucun ne peut écrire, supprimer ou aller sur Internet.

## Le chemin d'une question

1. L'utilisateur demande à Claude : « Quelles nouvelles sur Nvidia en novembre ? »
2. Claude lit la liste des outils (nom, docstring, schéma des arguments) et appelle
   `search_stories(query="Nvidia", since="2026-11-01", until="2026-11-30")`.
3. `server.py` vérifie les arguments (dates au format AAAA-MM-JJ, période dans le bon ordre, requête non vide), puis
   appelle `archive.search(...)`.
4. `archive.py` parcourt les briefs de la période et note chaque titre selon la part des mots de la requête qu'il
   contient.
5. Le serveur renvoie un objet `SearchOut` (pydantic). Le SDK MCP le transforme en JSON et en publie le schéma.
6. Claude répond en citant la date de chaque brief.

## Les fichiers

| Fichier | Rôle | Lignes à connaître |
|---|---|---|
| `src/ai_news_mcp/archive.py` | Lit les fichiers JSON de la veille, traduit les clés françaises, cherche et compte | `load_archive`, `parse_brief`, `Archive.search`, `Archive.most_mentioned` |
| `src/ai_news_mcp/server.py` | Déclare les 4 outils, la ressource `brief://{day}` et le prompt `weekly_report` | `create_server`, `parse_day`, `parse_period`, `READ_ONLY` |
| `tests/test_server.py` | 20 tests : un vrai client MCP parle au serveur en mémoire | `call`, `data` |
| `evals/questions.jsonl` | 40 questions et l'appel d'outil attendu pour chacune | les règles `eq`, `any`, `between`, `absent` |
| `evals/run_eval.py` | Pose chaque question à Claude (CLI Claude Code), relève le premier appel d'outil et le note | `ask`, `grade`, `check` |

## Les choix à savoir défendre

- **Lecture seule, déclarée** : chaque outil porte `read_only_hint=True` et `destructive_hint=False`. Le client
  (Claude Desktop, Claude Code) sait qu'il peut l'appeler sans demander de confirmation.
- **Les erreurs aident Claude à se corriger** : une date absente renvoie les dates les plus proches, un secteur
  inconnu renvoie la liste des secteurs valides. Claude relance alors le bon appel tout seul.
- **Un schéma de sortie pour chaque outil** : les modèles pydantic (`BriefOut`, `SearchOut`...) disent au client
  exactement ce qui revient. Pas de texte libre à deviner.
- **La date du brief = le jour d'envoi** (le nom du fichier). Le libellé français à l'intérieur du fichier n'est pas
  fiable : deux éditions de rattrapage portent le même libellé.
- **Les anciens briefs n'ont que les titres.** Depuis le 2026-12-09, la veille archive aussi le lien, le média et la
  couverture de chaque sujet (`story_record` dans `04_ACTUALITE_IA_TECH/veille/pipeline.py`). Le serveur accepte les
  deux formats.
- **L'évaluation teste le choix de l'outil, pas la prose** : c'est ce qui casse en premier quand on ajoute des
  outils. 3 questions hors sujet vérifient que Claude n'appelle pas d'outil pour rien.

## Les 3 passages à retaper toi-même

1. `Archive.search` (archive.py) : la notation par part des mots trouvés et la correspondance par préfixe.
2. `get_brief` (server.py) : la vérification de la date et le message d'erreur avec les dates proches.
3. `check` et `grade` (run_eval.py) : comment on décide qu'un appel d'outil est juste.

Méthode : ferme le fichier, réécris la fonction de mémoire, lance `uv run pytest -q`. Si les tests passent, tu la
maîtrises.

## Les commandes

```text
uv run pytest -q                                   # 20 tests, sans réseau ni modèle
uv run python evals/run_eval.py                    # les 40 questions (environ 3 minutes)
uv run python evals/run_eval.py --only b01,s03     # quelques questions seulement
npx @modelcontextprotocol/inspector uv run ai-news-mcp   # inspecteur MCP dans le navigateur (Node.js requis)
claude mcp add ai-news -- uv run --directory C:/dev/19_AI_NEWS_MCP ai-news-mcp   # brancher sur Claude Code
```

Pour suivre la veille en direct plutôt que la copie du dépôt : variable d'environnement
`AI_NEWS_ARCHIVE_DIR=C:\dev\04_ACTUALITE_IA_TECH\data\historique`.
