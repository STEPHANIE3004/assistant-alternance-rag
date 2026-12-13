# Assistant RAG pour les offres d'alternance

Un assistant qui répond en français à des questions sur les offres d'alternance en France **en citant les offres utilisées**. Il couvre tous les métiers, avec un filtre par domaine pour la data, l'IA, l'embarqué et le software.

![Démonstration : une question sur les alternances en logiciel embarqué, la réponse avec ses citations, puis les cartes des offres sources](docs/demo.gif)

*Démonstration sur les offres fictives du dépôt (aucune vraie offre).*

> **Projet en cours.** La collecte, la recherche, les réponses avec citations, l'API et l'interface sont écrites. L'évaluation, Docker et l'intégration continue arrivent dans les étapes suivantes.

## Avancement

- [x] Étape 1 : collecte des offres
- [x] Étape 2 : découpage et indexation (sentence-transformers, ChromaDB)
- [x] Étape 3 : réponses d'un LLM avec citations
- [x] Étape 4 : API FastAPI et interface Streamlit, avec la démonstration ci-dessus
- [ ] Étape 5 : évaluation sur 50 questions, avec trois méthodes de recherche (mots-clés BM25, embeddings, hybride), avec et sans filtre par domaine
- [ ] Étape 6 : Docker, intégration continue, et démo en ligne sur les offres fictives

## Installation

Il faut Python 3.13. Sous Windows (PowerShell) :

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pip install -e .
```

PyTorch est installé en version CPU : aucune carte graphique n'est nécessaire.

## Récupérer les offres

1. Créer un compte et une clé **de production** sur l'[espace développeurs La bonne alternance](https://api.apprentissage.beta.gouv.fr/fr/compte/profil).
2. Copier `.env.example` en `.env`, puis remplir `LBA_API_KEY`.
3. Lancer la collecte :

```powershell
.venv\Scripts\python scripts\recuperer_offres.py
```

Le résultat est enregistré dans `data/brut/offres.json`. Le script :

- lit en flux l'export complet de l'API (environ 800 Mo), sans l'enregistrer sur le disque ;
- ne garde que les offres actives, non expirées, et dont la source autorise la rediffusion ;
- donne à chaque offre un domaine d'après son titre : data, IA, embarqué, software, ou « autre » pour tous les autres métiers. Les titres trompeurs comme « développeur commercial » vont dans « autre » ;
- retire les doublons, car une même annonce est souvent publiée plusieurs fois ;
- réessaie en cas de panne passagère, en respectant la limite de 2 exports par minute.

### Combien d'offres ?

Collecte du 13 décembre 2026, sur l'export du jour :

| Étape | Offres |
|---|---|
| Offres dans l'export (hors entreprises sans offre déposée) | 10 298 |
| Actives, non expirées et rediffusables | 9 868 |
| Sans doublons | **7 693** |

Les 2 175 doublons viennent presque tous (2 166) d'une même source : un employeur qui publie plusieurs fois la même annonce, au même endroit et souvent avec le même texte (jusqu'à 32 fois). Un seul exemplaire est gardé, pour que la recherche ne renvoie pas plusieurs fois la même offre.

| Domaine | Offres |
|---|---|
| Data | 24 |
| IA | 16 |
| Software | 14 |
| Embarqué | 1 |
| Autres métiers | 7 638 |

**L'embarqué n'a qu'une seule offre dans l'export** : les questions et les résultats sur ce domaine reposent donc sur très peu de données.

Pourquoi si peu d'offres dans le numérique, alors que le site La bonne alternance en affiche des milliers ?

- **L'API ne diffuse que les offres que leur source autorise à republier.** D'après le [code source](https://github.com/mission-apprentissage/labonnealternance) du service, la recherche de l'API filtre sur ce critère, ce que ne fait pas la recherche du site.
- **Le site cherche large.** Pour « data analyst », il interroge les 35 codes métiers du domaine « Analyse de données, data », qui comprend aussi des métiers éloignés de la data.
- **La recherche par code ne suffit pas.** Le référentiel des métiers (ROME 4.0) éclate le numérique sur des dizaines de codes, et chaque code ne renvoie que quelques offres. C'est pourquoi la collecte lit l'export complet et classe les offres d'après leur titre.

Limites du classement par titre : il peut garder un titre ambigu, comme « Data Controller - Assistant comptable », ou manquer une offre dont le titre ne dit rien du domaine.

### Alternances et stages

L'API range toutes les offres en apprentissage ou en contrat de professionnalisation, mais 109 d'entre elles annoncent en fait un stage dans leur titre (« Stagiaire chargé de recrutement », « Stage 2027 - Ingénieur… »). Elles sont gardées, avec un champ `type_contrat` qui vaut `stage` quand le titre parle de stage sans parler d'alternance, et `alternance` sinon. Une offre « Stage ou alternance » reste donc une alternance, puisqu'elle l'accepte.

| Type | Offres |
|---|---|
| Alternance | 7 584 |
| Stage | 109 (dont 102 hors numérique, 4 en data) |

Le filtre `--contrat stage` ou `--contrat alternance` s'utilise comme le filtre par domaine, seul ou avec lui.

## Construire l'index de recherche

```powershell
.venv\Scripts\python scripts\indexer.py
```

Le calcul se fait une seule fois, sur le processeur. Il peut être interrompu (Ctrl+C) : relancer la même commande reprend là où il s'était arrêté. Pour essayer sans clé API, on peut indexer les offres fictives :

```powershell
.venv\Scripts\python scripts\indexer.py --source data\exemple\offres.json --index data\chroma_exemple
.venv\Scripts\python scripts\rechercher.py "travailler sur Linux embarqué" --index data\chroma_exemple
```

### Chiffres de l'index

Mesurés sur l'export du 13 décembre 2026, sur un ordinateur portable (Intel Core i7-6500U, 4 cœurs, sans carte graphique) :

| | |
|---|---|
| Offres | 7 693 |
| Extraits | 35 605 (4,6 par offre en moyenne, 21 au maximum) |
| Temps de calcul | 98,5 min (environ 6 extraits par seconde) |
| Taille sur le disque | 315 Mo |
| Temps d'une recherche | environ 0,1 à 0,2 s, modèle déjà chargé |

Le premier calcul est le seul long : une recherche ne calcule que le vecteur de la question. Quand seules les métadonnées changent (l'ajout du champ `type_contrat`, par exemple), relancer `indexer.py` les met à jour sans recalculer les vecteurs : 1,2 min au lieu de 98.

### Comment ça marche

1. **Découpage.** Chaque offre est coupée en extraits d'environ 800 caractères, de préférence en fin de paragraphe ou de phrase, avec 150 caractères repris d'un extrait au suivant. Le premier extrait contient la fiche de l'offre (titre, entreprise, lieu, contrat, durée, diplôme), et les suivants rappellent en tête le titre, l'entreprise et le lieu : chaque extrait reste compréhensible seul.
2. **Embeddings.** Le modèle [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) (gratuit, licence MIT, exécuté en local) transforme chaque extrait en un vecteur de 384 nombres. Deux textes de sens proche ont des vecteurs proches.
3. **Index.** ChromaDB enregistre les vecteurs sur le disque, avec le domaine de chaque offre. Les extraits sont ajoutés par lots, enregistrés dès qu'ils sont calculés : c'est ce qui permet de reprendre après une interruption. L'index retient aussi le modèle, la version du découpage et la date de l'export, et refuse de mélanger deux versions.
4. **Recherche.** La question est transformée en vecteur avec le même modèle, puis ChromaDB renvoie les extraits les plus proches. Les filtres par domaine (`--domaine data`) et par contrat (`--contrat stage`) restreignent la recherche avant le classement. Chaque offre n'apparaît qu'une fois, avec son meilleur extrait.

Choix de la taille des extraits : des extraits de 1 000 ou 1 100 caractères ne réduisaient le temps de calcul que d'environ 10 %, car ce temps dépend surtout du nombre total de mots. Les extraits de 800 caractères restent plus précis pour la recherche, et tous tiennent dans la limite de lecture du modèle (512 jetons ; 316 au maximum sur un échantillon de 1 425 extraits).

## Poser une question

Le LLM qui rédige les réponses se choisit dans le fichier `.env`, sans toucher au code : Groq (par défaut), Mistral, OpenAI, Ollama (local, sans clé) ou tout service compatible avec le format OpenAI. Copier `.env.example` en `.env`, puis remplir `LLM_API_KEY`, et `LLM_MODELE` pour un autre fournisseur que Groq. Chez Groq, le modèle par défaut est `openai/gpt-oss-120b` : c'est un modèle de production ouvert aux comptes gratuits, contrairement aux modèles Llama.

```powershell
.venv\Scripts\python scripts\demander.py "Quelles alternances en data analyse à Paris ?" --domaine data
```

**Tant que La bonne alternance n'a pas donné son accord, aucune vraie offre n'est envoyée à un LLM en ligne** (voir « Données et conformité »). Le programme vérifie chaque envoi et refuse si une offre retrouvée n'est pas fictive. Les vraies offres restent utilisables avec un modèle local (`LLM_FOURNISSEUR=ollama`).

### Exemples sur les offres fictives

Réponses de `openai/gpt-oss-120b` (Groq), obtenues avec l'index des offres fictives (`--index data\chroma_exemple`) :

> **Quelles alternances en Linux embarqué sont proposées, et dans quelles villes ?** (`--domaine embarque`)
> Alternance Linux embarqué à Strasbourg (67000) [1]
> [1] Alternance Linux embarqué — Rail Fictif — Strasbourg

> **Je cherche un stage en data : que propose-t-on, où, et pour combien de temps ?** (`--contrat stage`)
> Stage Data Analyst – Qualité des données, à Lyon (69002) ; durée de 6 mois [1]
> [1] Stage Data Analyst - Qualité des données — Banque Imaginaire — Lyon

> **Quel salaire propose Fictiva Énergie pour l'alternance de data analyst ?**
> Fictiva Énergie propose une rémunération de 1 350 € brut par mois pour l'alternance de data analyst. [1]
> [1] Alternance Data Analyst - Tableaux de bord — Fictiva Énergie — Paris

> **Y a-t-il une alternance en cybersécurité à Marseille ?**
> Je ne trouve pas cette information dans les offres disponibles.

Aucune offre fictive ne parle de cybersécurité : c'est le refus attendu.

### Comment la réponse est construite

1. **Recherche :** les 5 offres les plus proches de la question sont retrouvées dans l'index (voir plus haut).
2. **Contexte :** chaque offre est numérotée de [1] à [5], avec son lien, sa fiche (entreprise, lieu, contrat, durée) et le passage retrouvé.
3. **Consignes au LLM :** répondre en français, seulement à partir de ces offres, citer le numéro de l'offre après chaque information, et répondre « Je ne trouve pas cette information dans les offres disponibles. » quand les offres ne suffisent pas. Le texte des offres est présenté comme une donnée : le LLM ne doit suivre aucune instruction qu'il contiendrait.
4. **Vérification :** le programme relit les numéros cités. Il garde les offres citées comme sources, signale les numéros qui n'existent pas (citations inventées) et marque comme **non appuyée** une réponse qui n'est pas un refus et ne cite aucune offre. L'évaluation de l'étape 5 compte ces réponses.

La température est fixée à 0 pour que les réponses soient stables d'un essai à l'autre. Si aucune offre n'est retrouvée, l'assistant refuse sans appeler le LLM.

## API et interface

### Démonstration sur les offres fictives

Une seule commande lance l'index des offres fictives, l'API et l'interface (il faut une clé LLM dans `.env`) :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1
```

L'interface s'ouvre sur http://127.0.0.1:8501. Questions qui marchent bien :

- « Quelles alternances en logiciel embarqué sont proposées, et où ? »
- « Je cherche un stage en data : où, et pour combien de temps ? » (type de contrat : Stage)
- « Y a-t-il une alternance en cybersécurité à Marseille ? » (refus attendu)

### API

```powershell
.venv\Scripts\python scripts\lancer_api.py                              # vraies offres
.venv\Scripts\python scripts\lancer_api.py --index data\chroma_exemple   # offres fictives
```

La documentation interactive est sur http://localhost:8000/docs.

| Route | Rôle |
|---|---|
| `GET /health` | État du service : nombre d'extraits indexés, modèle LLM, LLM local ou en ligne, problème de configuration éventuel |
| `POST /ask` | Pose une question : `{"question": "...", "domaine": "data", "contrat": "stage", "k": 5}`. Seule `question` est obligatoire |

Réponses possibles de `/ask` :

| Code | Signification |
|---|---|
| 200 | Réponse, sources citées, sources lues, citations inventées, indicateur « non appuyée » |
| 403 | Garde-fou : de vraies offres partiraient vers un LLM en ligne sans autorisation |
| 422 | Demande invalide (question trop courte ou trop longue, domaine ou contrat inconnu, `k` hors de 1 à 10) |
| 502 | Le fournisseur du LLM n'a pas répondu |
| 503 | LLM non configuré dans `.env` |

L'API charge l'index, le modèle d'embeddings et le client LLM une seule fois au démarrage, et n'écoute que sur cet ordinateur (`127.0.0.1`).

### Interface

```powershell
.venv\Scripts\python -m streamlit run interface.py
```

L'interface interroge l'API (adresse modifiable avec la variable `API_URL`). Elle affiche la réponse, puis une carte cliquable par offre citée (numéro, titre, entreprise, ville, domaine et type de contrat), qui ouvre l'offre dans un nouvel onglet. Elle signale les réponses non appuyées et les citations inventées. Le texte des offres est échappé avant d'être affiché, et seuls les liens `http(s)` sont acceptés : une offre ne peut pas injecter de code dans la page.

## Données et conformité

**Ce dépôt ne contient aucune vraie offre.** C'est un choix volontaire.

Les [conditions d'utilisation](https://api.apprentissage.beta.gouv.fr/fr/cgu) de l'API (article 5.2, version du 31 mars 2025) demandent de ne pas commercialiser les données reçues et de ne pas les communiquer à des tiers en dehors des cas prévus par la loi. Le site affiche aussi une licence ouverte etalab-2.0 pour ses contenus. Comme ces deux textes ne s'accordent pas clairement, le projet applique le plus strict.

| Élément | Où se trouve-t-il ? |
|---|---|
| Vraies offres et index de recherche | Sur le poste de travail seulement, ignorés par Git |
| Clés API (La bonne alternance, LLM) | Dans `.env`, ignoré par Git |
| 19 offres **fictives** | Dans [`data/exemple/offres.json`](data/exemple/offres.json), pour les tests et la démonstration |

Autres règles suivies :

- **Données personnelles :** les e-mails et les numéros de téléphone repérés dans les textes sont masqués dès la collecte. Le repérage est automatique : il peut manquer un format inhabituel, et il ne masque pas les noms de personnes.
- **LLM en ligne :** les CGU interdisent de communiquer les données à des tiers, et un fournisseur de LLM en est un. Une demande d'accord a été envoyée à La bonne alternance. En attendant, le programme refuse d'envoyer une vraie offre à un LLM en ligne : seules les offres fictives partent chez Groq, et les vraies offres ne passent que par un modèle local. Pour lever ce blocage une fois l'accord obtenu, il faudra écrire `LLM_OFFRES_REELLES=oui` dans `.env`.
- **Gratuité :** l'API est [réservée aux services entièrement gratuits pour les candidats](https://api.apprentissage.beta.gouv.fr/fr/explorer/recherche-offre). Ce projet est un travail d'étude gratuit.
- **Fraîcheur :** les offres sont une photo prise le jour de la collecte. Le lien de chaque offre permet de vérifier si elle est toujours ouverte.

Chacun peut reproduire la collecte avec sa propre clé gratuite.

## Limites

- **Embarqué :** l'export du 13 décembre 2026 ne contient qu'une seule offre de ce domaine. Les questions et les résultats sur l'embarqué reposent donc sur très peu de données.
- **Données personnelles :** le masquage automatique repère les e-mails et les numéros de téléphone, mais pas les noms de personnes cités dans une offre.
- **Stages :** ils sont repérés d'après le titre. Une offre qui ne parle de stage que dans sa description reste classée en alternance.
- **Classement par domaine :** il se fait d'après le titre de l'offre. Il peut garder un titre ambigu (« Data Controller - Assistant comptable ») ou manquer une offre dont le titre ne dit rien du domaine.
- **Dépendance au LLM :** les réponses rédigées dépendent du fournisseur choisi dans `.env` (disponibilité, quotas, conditions d'utilisation, évolution des modèles). La recherche des offres, elle, tourne entièrement en local.
- **Données datées :** les offres sont une photo prise le jour de l'export. Une offre peut avoir été pourvue depuis : le lien de chaque source permet de vérifier.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

Les tests n'appellent pas Internet : les réponses de l'API sont simulées.

## Licence

Code sous [licence MIT](LICENSE). Cette licence ne couvre pas les offres récupérées avec l'API.
