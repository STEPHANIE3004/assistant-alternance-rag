# Image de l'assistant : l'API, et l'interface avec une autre commande (voir docker-compose.yml).
# Elle ne contient que les 19 offres fictives : les vraies offres et l'index réel restent hors de l'image
# (voir .dockerignore) et se montent au besoin comme un volume.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/app/.cache/huggingface

WORKDIR /app

# Dépendances d'abord : cette couche reste en cache tant que requirements.txt ne change pas.
# requirements.txt pointe vers le dépôt CPU de PyTorch : pas de bibliothèques pour carte graphique.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY pyproject.toml ./
COPY src ./src
# Installation « éditable » : le code reste dans /app, où l'API cherche data/ et .env.
RUN pip install --no-deps -e .

COPY scripts ./scripts
COPY data/exemple ./data/exemple
# La page Altia : l'interface utilise sa photo, et ses offres en mode démo.
COPY site ./site
COPY .streamlit ./.streamlit
COPY interface.py ./

# Téléchargement du modèle d'embeddings et index des offres fictives, une fois pour toutes à la construction :
# le conteneur démarre ensuite sans accès à Hugging Face.
RUN python scripts/indexer.py --source data/exemple/offres.json --index data/chroma_exemple

# Utilisateur sans droits d'administration
RUN useradd --create-home assistant && chown -R assistant /app
USER assistant

EXPOSE 8000
# Les clés (LLM_API_KEY...) se passent au lancement : docker run --env-file .env ...
CMD ["python", "scripts/lancer_api.py", "--index", "data/chroma_exemple", "--hote", "0.0.0.0"]
