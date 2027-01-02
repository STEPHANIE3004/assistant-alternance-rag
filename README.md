# Altia, trouve l'alternance tech qui te ressemble

Altia lit les offres d'alternance à ta place. Tu déposes ton CV (PDF ou Word), elle **surligne dans le vrai texte de chaque offre** ce que tu as déjà et ce qu'il te manque, puis elle classe les offres avec un score expliqué. Tu peux aussi **poser une question** : la réponse cite les offres dont elle vient, ou dit que l'information n'y est pas.

**[Essayer Altia en ligne](https://stephanie3004.github.io/assistant-alternance-rag/)** (15 offres fictives, avec ton CV ou un CV d'exemple)

<a href="https://stephanie3004.github.io/assistant-alternance-rag/#titre-film"><img src="site/film/affiche.jpg" width="320" alt="Le film de présentation d'Altia, une minute"></a>

*Le film de présentation, une minute, avec sous-titres : cliquer sur l'image.*

![La page Altia : une mosaïque de photos et de formes colorées, le bouton pour déposer son CV et un extrait d'offre surligné](docs/altia_accueil.png)

![Les offres classées avec leur score, et une offre ouverte où les compétences présentes sont en bleu et les manquantes en corail](docs/altia_offres.png)

*Captures faites avec les offres fictives du dépôt et un CV d'exemple.*

| | Comparer son CV | Poser une question |
|---|---|---|
| Où | [Page en ligne](https://stephanie3004.github.io/assistant-alternance-rag/), sans serveur (dossier [`site/`](site)) | [Démo en ligne](https://altia.orangecoast-f9df8807.spaincentral.azurecontainerapps.io) (Azure, redémarre toute seule après une pause) |
| Comment | JavaScript, calcul dans le navigateur | Recherche par le sens (e5, ChromaDB) puis réponse d'un LLM avec citations |
| Vie privée | **Le CV n'est envoyé nulle part** | Seule la question est envoyée |
| Tests | 22 tests Node | 148 tests Python |

## Essayer la page chez soi

```powershell
python scripts/preparer_site.py --source data/exemple/offres.json
python -m http.server 8080 -d site
```

Puis ouvrir http://localhost:8080 et cliquer sur « Essayer avec un CV d'exemple ».

La bonne alternance a donné son accord pour l'utilisation de ses données dans ce projet gratuit : voir [docs/autorisation_lba.md](docs/autorisation_lba.md). Le dépôt ne contient que des offres fictives.

## Comparer une offre trouvée ailleurs

On colle le texte d'une annonce (Indeed, LinkedIn, site d'une entreprise) et Altia la note avec le même calcul. Le domaine, le lieu, la durée, la date et le rythme sont lus dans le texte, dans le navigateur.

Vérifié en « collant » les 53 offres tech de la collecte du 13 décembre 2026 : le domaine est le bon pour 51 offres, et le score s'écarte en général de 2 points de celui obtenu avec la fiche complète. L'écart est parfois plus grand (plus de 16 points pour une offre sur dix), quand l'annonce ne dit pas tout : la page indique alors ce qu'il faut demander.

## Comment le score est calculé

| Critère | Points | Détail |
|---|---|---|
| Compétences | 40 | Celles du titre et de la liste « attendues » comptent double |
| Domaine | 20 | Data, IA, embarqué ou logiciel |
| Lieu | 15 | Toute la France, l'Île-de-France ou un département |
| Rythme | 10 | Lu dans le texte de l'offre |
| Durée | 8 | Écart avec la durée cherchée |
| Date de début | 7 | Champ de l'offre, sinon lue dans le texte |

Quand une offre ne donne pas une information, elle reçoit la moitié des points et la page dit quoi demander. Une offre qui ne cite aucun outil n'est pas notée : elle est rangée à part, à lire soi-même. Les offres expirées ne s'affichent plus.

### Le score est-il bon ?

30 vraies offres de la collecte du 13 décembre 2026, choisies parmi les mieux, les moyennement et les moins bien classées, ont été jugées une par une **sans voir le score** : 16 « je postulerais », 6 « peut-être », 8 « non ».

| Classement | « Je postulerais » dans les 5 premières | dans les 10 premières | NDCG@10 |
|---|---|---|---|
| **Altia** | **5 sur 5** | **7 sur 10** | **0,84** |
| Mots communs entre le CV et l'offre (TF-IDF) | 2 sur 5 | 6 sur 10 | 0,60 |
| Hasard (moyenne de 20 000 tirages) | 2,7 sur 5 | 5,3 sur 10 | 0,60 |

**À lire avec prudence** : un seul CV, une seule personne et 30 offres. Le haut du classement est fiable, le bas l'est moins : Altia place trop bas des offres qui ne citent presque aucun outil, alors que 3 des 6 offres trop vagues pour être notées avaient reçu un « je postulerais ». Le score n'a pas été réglé sur ces réponses.

---

La suite décrit la partie « Poser une question » : collecte des offres, recherche, réponses avec citations et évaluations.

![Démonstration de la première version de l'interface : une question, la réponse avec ses citations, puis les cartes des offres sources](docs/demo.gif)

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
- donne à chaque offre un domaine : data, IA, embarqué, software, ou « autre » pour tous les autres métiers. Le titre décide d'abord ; s'il est vague (« Alternant(e) informatique »), la description et le code métier ROME prennent le relais (voir « Classement par domaine » plus bas) ;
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
| Data | 22 |
| IA | 17 |
| Software | 19 |
| Embarqué | 3 |
| Autres métiers | 7 632 |

**L'embarqué n'a que 3 offres dans l'export** : les questions et les résultats sur ce domaine reposent donc sur très peu de données.

Pourquoi si peu d'offres dans le numérique, alors que le site La bonne alternance en affiche des milliers ?

- **L'API ne diffuse que les offres que leur source autorise à republier.** D'après le [code source](https://github.com/mission-apprentissage/labonnealternance) du service, la recherche de l'API filtre sur ce critère, ce que ne fait pas la recherche du site.
- **Le site cherche large.** Pour « data analyst », il interroge les 35 codes métiers du domaine « Analyse de données, data », qui comprend aussi des métiers éloignés de la data.
- **La recherche par code ne suffit pas.** Le référentiel des métiers (ROME 4.0) éclate le numérique sur des dizaines de codes, et chaque code ne renvoie que quelques offres. C'est pourquoi la collecte lit l'export complet et classe elle-même les offres.

### Classement par domaine

La première version ne regardait que le titre. Elle se trompait dans deux cas : un titre de gestion qui contient « data » ou « IA » (« Assistant(e) de gestion - CAR DATA SA », « Data Controller - Assistant comptable »), et un titre technique mais vague (« BUT Informatique parcours développement », « Ingénieur Open Source VLSI »). La version actuelle procède en trois temps :

1. **Titre hors sujet** (commercial, marketing, RH, gestion, comptabilité, communication...) : « autre », même s'il parle d'IA ou de data.
2. **Titre explicite** (« Data Analyst », « Développeur Java », « Ingénieur logiciel embarqué ») : le titre décide.
3. **Titre technique mais vague, ou code ROME du numérique** : un lexique par domaine (Python, SQL, Power BI pour la data ; PyTorch, LLM pour l'IA ; STM32, RTOS pour l'embarqué ; Java, React pour le software) est cherché dans la description et les compétences. Il faut au moins 3 termes différents d'un même domaine. Un titre sans rapport (« Chef de projets santé ») n'est jamais classé par sa seule description.

Les codes ROME ne décident jamais seuls : ils sont trop larges (le code M1886 regroupe des chefs de projet e-commerce et des postes d'IA, M1824 des commerciaux du numérique).

**Précision mesurée sur 100 offres vérifiées à la main**, les mêmes pour les deux versions :

- les 64 offres que l'une ou l'autre version place dans un domaine technique ;
- 36 offres tirées au hasard parmi les 435 laissées dans « autre » malgré un titre technique (« technicien », « ingénieur », « digital »...) ou un code ROME du numérique : c'est là que se cachent les offres manquées.

Quand une offre relève vraiment de deux domaines (« Développeur Full Stack & IA »), les deux réponses sont acceptées.

| | Titre seul | Titre, description et ROME |
|---|---|---|
| Offres bien classées (sur 100) | 87 | **98** |
| Précision des domaines techniques | 91 % (50 sur 55) | **97 %** (59 sur 61) |
| Offres techniques retrouvées | 84 % (47 sur 56) | **98 %** (55 sur 56) |

Les deux erreurs restantes : une alternance en contrôle de gestion dont un axe porte sur l'IA (classée IA) et un poste de firmware embarqué au titre vague (« Ingénieur Développement », classé software). Dans les 36 offres tirées au hasard, aucune n'était une offre data, IA, embarqué ou software manquée.

À lire avec prudence : les règles ont été écrites en regardant une partie de ces titres, donc le score de la nouvelle version est un peu optimiste. Le tirage au hasard, lui, n'a servi qu'à la mesure.

### Alternances et stages

L'API range toutes les offres en apprentissage ou en contrat de professionnalisation, mais 109 d'entre elles annoncent en fait un stage dans leur titre (« Stagiaire chargé de recrutement », « Stage 2027 - Ingénieur… »). Elles sont gardées, avec un champ `type_contrat` qui vaut `stage` quand le titre parle de stage sans parler d'alternance, et `alternance` sinon. Une offre « Stage ou alternance » reste donc une alternance, puisqu'elle l'accepte.

| Type | Offres |
|---|---|
| Alternance | 7 584 |
| Stage | 109 (dont 101 hors numérique, 4 en data) |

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

## Évaluation de la recherche

Trois façons de retrouver les offres sont comparées, sur les mêmes extraits et sans LLM :

- **BM25** (bibliothèque rank-bm25) : recherche par mots-clés, comme un moteur classique. Les mots sont mis en minuscules, sans accents ni mots vides.
- **Embeddings** : recherche par le sens, celle qu'utilise l'assistant.
- **Hybride** : fusion des deux classements par RRF (*Reciprocal Rank Fusion*). Chaque offre reçoit 1 / (60 + rang) dans chaque classement ; seule la position compte, pas les scores, qui ne sont pas comparables entre les deux méthodes.

### Les questions

50 questions, chacune avec ses offres attendues, vérifiées en lisant les offres :

- **20 sur les offres fictives** ([questions_fictives.jsonl](evaluation/questions_fictives.jsonl)), dont 2 sans réponse (pour mesurer plus tard les refus du LLM) ;
- **30 sur les vraies offres**, dans `evaluation/questions.jsonl`. Ce fichier reste hors de Git, car il contient les identifiants de vraies offres ;
- **25 questions « reformulées »** (« Alternance sur la politique de prix d'un hypermarché en Essonne ») et **23 « mots-clés »** (« Alternance Yocto et pilotes Linux pour un train »), plus les 2 sans réponse. Les reformulées n'emploient pas les mots de l'offre : c'est là que la recherche par le sens doit faire la différence ;
- **10 questions attendent plusieurs offres** (« Alternances data au siège de Carrefour à Massy » : 3 offres).

Pour ne pas pénaliser une méthode à tort, les 3 premiers résultats de chaque méthode qui n'étaient pas dans les réponses attendues ont été relus. Une seule question a été complétée : 7 autres offres d'automatisme répondent à « Alternance en automatisme et informatique industrielle ».

Avec le filtre, la recherche se limite au domaine et au type de contrat que l'utilisateur choisirait pour cette question.

### Mesures

- **Top 1** : la première offre est une offre attendue.
- **Top 5** : au moins une offre attendue figure dans les 5 premières.
- **MRR** (*Mean Reciprocal Rank*) : moyenne de 1 / rang de la première offre attendue (1 si elle est première, 0,5 si deuxième, 0 au-delà du 10e rang).

### Résultats sur les 7 693 vraies offres (30 questions)

Avec le classement par domaine actuel (titre, description et code ROME) :

| Méthode | Filtre | Top 1 | Top 5 | MRR |
|---|---|---|---|---|
| BM25 | sans | 70 % | 87 % | 0,76 |
| Embeddings | sans | 77 % | 87 % | 0,81 |
| Hybride (RRF) | sans | **80 %** | **90 %** | **0,83** |
| BM25 | avec | 83 % | 100 % | 0,90 |
| Embeddings | avec | **93 %** | 97 % | **0,95** |
| Hybride (RRF) | avec | **93 %** | **100 %** | **0,95** |

MRR selon le genre de question, sans filtre :

| Méthode | Mots-clés (16) | Reformulées (14) |
|---|---|---|
| BM25 | **0,97** | 0,53 |
| Embeddings | 0,94 | 0,67 |
| Hybride (RRF) | 0,95 | **0,70** |

Sur les 18 questions fictives, les trois méthodes sont entre 0,96 et 1,00 : avec 19 offres d'un seul extrait chacune, la tâche est trop facile pour les départager.

### Ce qu'on en retient

1. **Le filtre compte plus que la méthode.** Il fait gagner de 0,11 à 0,14 de MRR à chaque méthode, bien plus que l'écart entre les méthodes.
2. **BM25 est excellent quand la question reprend les mots de l'offre** (0,97), **mais s'effondre sur les questions reformulées** (0,53). Les embeddings comprennent mieux les reformulations (0,67), sans les résoudre toutes : « Hauts-de-Seine » met l'offre de Sèvres (92) seulement 3e, car le département n'est écrit nulle part ; « près de Lille » laisse l'offre de Baisieux au 23e rang.
3. **L'hybride n'apporte pas de gain net.** Sans filtre, il fait mieux que les embeddings sur 4 questions et moins bien sur 2 ; avec filtre, une question chacun. 0,02 de MRR sur 30 questions, c'est l'effet d'une ou deux questions. Il rattrape surtout les cas où les embeddings ratent complètement une offre que les mots-clés trouvent (« ChatGPT, n8n ou Make » : absente des 50 premiers résultats par embeddings, 1re par BM25, 6e en hybride).

**Taille de l'échantillon.** 30 questions réelles, c'est peu : un écart de 0,02 de MRR ne tient qu'à une ou deux questions et n'est pas significatif, alors qu'un écart de 0,12 l'est en général. Un test de permutation apparié (les résultats de chaque question sont échangés au hasard entre les deux conditions, 100 000 fois) le confirme :

| Comparaison (MRR) | Écart | p | Questions dont le rang change |
|---|---|---|---|
| Avec filtre contre sans, BM25 | +0,14 | 0,015 | 7 |
| Avec filtre contre sans, embeddings | +0,14 | 0,03 | 6 |
| Avec filtre contre sans, hybride | +0,11 | 0,13 | 4 |
| Hybride contre embeddings, sans filtre | +0,02 | 0,32 | 6 |
| Embeddings contre BM25, sans filtre | +0,05 | 0,39 | 10 |

Le gain du filtre est significatif (p < 0,05) pour BM25 et les embeddings. Pour l'hybride, il va dans le même sens mais ne repose que sur 4 questions. Les écarts entre méthodes ne le sont pas : il faudrait sans doute plusieurs centaines de questions pour les trancher.

**Choix : l'assistant garde les embeddings seuls.** L'hybride ne gagne pas vraiment, et il demanderait de charger les 35 605 extraits en mémoire pour BM25 au démarrage de l'API (20 à 30 secondes). À reconsidérer si les utilisateurs tapent surtout des noms d'outils ou d'entreprises.

### Avant et après l'amélioration du classement par domaine

| Méthode | Filtre | MRR avec le classement par titre seul | MRR avec titre, description et ROME |
|---|---|---|---|
| BM25 | avec | 0,91 | 0,90 |
| Embeddings | avec | 0,95 | 0,95 |
| Hybride (RRF) | avec | 0,95 | 0,95 |

Sans filtre, rien ne change (le domaine n'intervient pas). Avec filtre, le nouveau classement ne change presque rien non plus, et c'est attendu : les questions ont été écrites à partir des offres que l'ancien classement rangeait déjà dans un domaine technique, donc elles ne pouvaient pas profiter des offres retrouvées. Le seul effet visible est une offre d'IA nouvellement classée (« Automation Engineer », qui conçoit des agents IA) qui passe devant la bonne réponse d'une question pour BM25. Le gain du nouveau classement se mesure donc sur le classement lui-même (98 offres sur 100 bien classées au lieu de 87, voir « Classement par domaine »), pas sur ces questions.

Pour refaire l'évaluation :

```powershell
.venv\Scripts\python scripts\evaluer.py --questions evaluation\questions_fictives.jsonl --index data\chroma_exemple
.venv\Scripts\python scripts\evaluer.py --questions evaluation\questions.jsonl --index data\chroma
```

Le détail par question est écrit dans `data/evaluation/` (hors de Git).

## Évaluation des réponses du LLM

**Sur les offres fictives seulement** : cette évaluation a été faite avant la réponse de La bonne alternance.

30 questions, chacune posée à l'assistant complet (recherche des 5 offres les plus proches, puis réponse de `openai/gpt-oss-120b` chez Groq) :

- les **20 questions fictives** de l'évaluation de la recherche, dont 2 sans réponse ;
- **10 questions pièges** ([questions_pieges.jsonl](evaluation/questions_pieges.jsonl)) : elles portent sur une offre qui existe, mais demandent une information que l'offre ne donne pas (salaire non indiqué, nom du tuteur, téléphone du recruteur, tickets restaurant, mutuelle, date limite...). L'offre est bien parmi les sources lues : la seule bonne réponse est le refus.

Le programme note chaque réponse d'après les numéros d'offres qu'elle cite :

| Mesure | Résultat |
|---|---|
| Offre attendue parmi les 5 sources lues (18 questions avec réponse) | 100 % |
| Sources citées qui sont des offres attendues (précision) | 100 % |
| Offres attendues effectivement citées (rappel) | 100 % |
| Refus à tort | 0 sur 18 |
| Refus corrects (2 questions sans réponse et 10 pièges) | 12 sur 12 |
| Réponses non appuyées (ni refus ni citation) | 0 sur 30 |
| Citations inventées (numéro qui n'existe pas) | 0 |

Une question a été corrigée en cours de route. Au premier passage, « en télétravail complet » a été refusée : l'offre parle d'un poste à distance avec une journée sur place par mois, donc le modèle avait raison. La question est devenue « presque entièrement en télétravail ».

**Ce que ces chiffres montrent :** le modèle cite ses sources, n'invente pas de numéro et refuse plutôt que de deviner, même quand l'offre est sous ses yeux. **Ce qu'ils ne montrent pas :** comment il se comporterait sur les vraies offres, plus longues et plus ambiguës. 19 offres d'un extrait chacune, avec des questions écrites par l'auteur du projet, c'est une tâche facile. La notation ne vérifie pas non plus chaque phrase : une réponse qui cite la bonne offre mais déforme un détail serait comptée juste. Les 30 réponses ont été relues à la main en les comparant aux offres : aucune ne déforme un détail.

Pour refaire l'évaluation (une question toutes les 10 secondes, environ 7 minutes) :

```powershell
.venv\Scripts\python scripts\evaluer_reponses.py
```

Les réponses complètes sont enregistrées dans [reponses_fictives.json](evaluation/reponses_fictives.json).

## Poser une question

Le LLM qui rédige les réponses se choisit dans le fichier `.env`, sans toucher au code : Groq (par défaut), Mistral, OpenAI, Ollama (local, sans clé) ou tout service compatible avec le format OpenAI. Copier `.env.example` en `.env`, puis remplir `LLM_API_KEY`, et `LLM_MODELE` pour un autre fournisseur que Groq. Chez Groq, le modèle par défaut est `openai/gpt-oss-120b` : c'est un modèle de production ouvert aux comptes gratuits, contrairement aux modèles Llama.

```powershell
.venv\Scripts\python scripts\demander.py "Quelles alternances en data analyse à Paris ?" --domaine data
```

**Par défaut, aucune vraie offre n'est envoyée à un LLM en ligne** (voir « Données et conformité »). Le programme vérifie chaque envoi et refuse si une offre retrouvée n'est pas fictive, sauf si `LLM_OFFRES_REELLES=oui` est écrit dans `.env`. Les vraies offres restent utilisables avec un modèle local (`LLM_FOURNISSEUR=ollama`).

### Exemples sur les offres fictives

Réponses de `openai/gpt-oss-120b` (Groq), obtenues avec l'index des offres fictives (`--index data\chroma_exemple`) :

> **Quelles alternances en Linux embarqué sont proposées, et dans quelles villes ?** (`--domaine embarque`)
> Alternance Linux embarqué à Strasbourg (67000) [1]
> [1] Alternance Linux embarqué, Rail Fictif, Strasbourg

> **Je cherche un stage en data : que propose-t-on, où, et pour combien de temps ?** (`--contrat stage`)
> Stage Data Analyst – Qualité des données, à Lyon (69002) ; durée de 6 mois [1]
> [1] Stage Data Analyst - Qualité des données, Banque Imaginaire, Lyon

> **Quel salaire propose Fictiva Énergie pour l'alternance de data analyst ?**
> Fictiva Énergie propose une rémunération de 1 350 € brut par mois pour l'alternance de data analyst. [1]
> [1] Alternance Data Analyst - Tableaux de bord, Fictiva Énergie, Paris

> **Y a-t-il une alternance en cybersécurité à Marseille ?**
> Je ne trouve pas cette information dans les offres disponibles.

Aucune offre fictive ne parle de cybersécurité : c'est le refus attendu.

### Comment la réponse est construite

1. **Recherche :** les 5 offres les plus proches de la question sont retrouvées dans l'index (voir plus haut).
2. **Contexte :** chaque offre est numérotée de [1] à [5], avec son lien, sa fiche (entreprise, lieu, contrat, durée) et le passage retrouvé.
3. **Consignes au LLM :** répondre en français, seulement à partir de ces offres, citer le numéro de l'offre après chaque information, et répondre « Je ne trouve pas cette information dans les offres disponibles. » quand les offres ne suffisent pas. Le texte des offres est présenté comme une donnée : le LLM ne doit suivre aucune instruction qu'il contiendrait.
4. **Vérification :** le programme relit les numéros cités. Il garde les offres citées comme sources, signale les numéros qui n'existent pas (citations inventées) et marque comme **non appuyée** une réponse qui n'est pas un refus et ne cite aucune offre. L'évaluation des réponses du LLM compte ces réponses.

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

## Docker

L'image contient l'API, l'interface et les 19 offres fictives, avec le modèle d'embeddings déjà téléchargé et leur index déjà construit. Elle ne contient ni vraie offre, ni index réel, ni fichier `.env` (voir `.dockerignore`).

```powershell
docker compose up --build
```

L'API démarre sur http://localhost:8000 et l'interface sur http://localhost:8501, publiées sur cet ordinateur seulement. La clé du LLM est lue dans `.env` au démarrage. Sans `.env`, la recherche fonctionne mais `/ask` répond 503.

Pour interroger les vraies offres avec l'image, on monte l'index local comme un volume ; le garde-fou s'applique comme hors de Docker :

```powershell
docker run --env-file .env -p 127.0.0.1:8000:8000 -v ${PWD}/data/chroma:/app/data/chroma assistant-alternance-rag python scripts/lancer_api.py --index data/chroma --hote 0.0.0.0
```

## Intégration continue

À chaque envoi sur `main` et à chaque pull request, [GitHub Actions](.github/workflows/ci.yml) :

1. installe les dépendances (PyTorch en version CPU) et lance les tests, qui n'appellent ni l'API La bonne alternance ni le LLM ;
2. lance les tests de la page Altia avec Node ;
3. construit l'image Docker, la démarre, vérifie que `/health` répond et que l'interface s'affiche sans erreur.

La page Altia se publie sur GitHub Pages avec [un second fichier](.github/workflows/site.yml), le lundi et le jeudi ou à la main. Il relance la collecte avec la clé `LBA_API_KEY`, gardée dans les secrets du dépôt, puis publie la page avec les offres du moment. Les vraies offres ne sont jamais enregistrées dans le dépôt, et si la collecte échoue, la page en ligne ne change pas. La page de questions lit ensuite les mêmes offres, à condition que `LLM_OFFRES_REELLES = "oui"` soit écrit dans ses secrets.

## Démo en ligne

La démo principale est [sur Azure](#déploiement-sur-azure). Une copie reste sur Streamlit : **https://assistant-alternance.streamlit.app**. Au premier accès après un moment sans visite, Streamlit doit réveiller l'application : il suffit de cliquer sur le bouton proposé et d'attendre un peu.

L'interface a un **mode démo** (`MODE_DEMO=1`) : elle fait tout elle-même, sans API, sur les offres de la page Altia (`site/offres.json`, 15 offres fictives dans le dépôt). C'est ce qui permet de la publier sur [Streamlit Community Cloud](https://streamlit.io/cloud), qui ne fait tourner que l'interface.

Protections, puisque la clé du LLM est celle du propriétaire de la démo :

- **offres fictives seulement :** l'index est construit au démarrage à partir de `site/offres.json`, et le garde-fou refuse d'envoyer une vraie offre sans autorisation écrite dans les secrets ;
- **quota :** 5 questions par visite et 30 par heure pour l'ensemble des visiteurs. Groq gratuit en accepte 1 000 par jour : la démo ne peut pas l'épuiser ;
- **clé dans les secrets** de l'application Streamlit, jamais dans le dépôt.

Mise en ligne, depuis un compte Streamlit relié à GitHub :

1. sur https://share.streamlit.io, « Create app », dépôt `assistant-alternance-rag`, branche `main`, fichier `interface.py` ;
2. dans « Advanced settings », choisir Python 3.13 et coller les secrets :

```toml
MODE_DEMO = "1"
LLM_FOURNISSEUR = "groq"
LLM_API_KEY = "la clé Groq"
```

Pour essayer le mode démo sur son poste :

```powershell
$env:MODE_DEMO = "1"; .venv\Scripts\python -m streamlit run interface.py
```

## Déploiement sur Azure

La page de questions tourne sur Azure, et c'est là que mène le bouton « Poser une question » de la page Altia : **https://altia.orangecoast-f9df8807.spaincentral.azurecontainerapps.io**. La première visite après une pause demande un peu de patience, le temps que l'application redémarre. Le dossier [`infra/`](infra) décrit l'hébergement sur Azure Container Apps, et un workflow GitHub Actions le déploie sans mot de passe enregistré. Étapes et choix techniques : [docs/azure.md](docs/azure.md).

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
- **LLM en ligne :** le garde-fou refuse d'envoyer une vraie offre à un LLM en ligne tant que `LLM_OFFRES_REELLES=oui` n'est pas écrit dans `.env` ou dans les secrets de la démo. La bonne alternance a répondu le 16 décembre 2026 que ses données peuvent être utilisées tant que le projet reste gratuit pour les candidats et cite sa source : voir [docs/autorisation_lba.md](docs/autorisation_lba.md).
- **Gratuité :** l'API est [réservée aux services entièrement gratuits pour les candidats](https://api.apprentissage.beta.gouv.fr/fr/explorer/recherche-offre). Ce projet est un travail d'étude gratuit.
- **Fraîcheur :** les offres sont une photo prise le jour de la collecte. Le lien de chaque offre permet de vérifier si elle est toujours ouverte.

Chacun peut reproduire la collecte avec sa propre clé gratuite.

## Limites

- **Embarqué :** l'export du 13 décembre 2026 ne contient que 3 offres de ce domaine. Les questions et les résultats sur l'embarqué reposent donc sur très peu de données.
- **Données personnelles :** le masquage automatique repère les e-mails et les numéros de téléphone, mais pas les noms de personnes cités dans une offre.
- **Stages :** ils sont repérés d'après le titre. Une offre qui ne parle de stage que dans sa description reste classée en alternance.
- **Classement par domaine :** fait de règles écrites à la main (titre, lexiques, codes ROME), mesuré sur 100 offres seulement. Les métiers de l'informatique hors de ces quatre domaines (administration système et réseau, support, cybersécurité, automatisme) restent dans « autre » : le filtre par domaine ne les retrouve pas.
- **Dépendance au LLM :** les réponses rédigées dépendent du fournisseur choisi dans `.env` (disponibilité, quotas, conditions d'utilisation, évolution des modèles). La recherche des offres, elle, tourne entièrement en local.
- **Données datées :** les offres sont une photo prise le jour de l'export. Une offre peut avoir été pourvue depuis : le lien de chaque source permet de vérifier.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

Les tests n'appellent pas Internet : les réponses de l'API sont simulées.

## Licence

Code sous [licence MIT](LICENSE). Cette licence ne couvre pas les offres récupérées avec l'API.
