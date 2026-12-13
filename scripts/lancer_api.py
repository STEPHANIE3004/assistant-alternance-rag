"""Lance l'API sur http://localhost:8000 (documentation interactive : /docs).

Exemples :
    python scripts/lancer_api.py                                  # vraies offres (data/chroma)
    python scripts/lancer_api.py --index data/chroma_exemple      # offres fictives, pour la démo
    python scripts/lancer_api.py --hote 0.0.0.0                   # dans un conteneur Docker
"""

import argparse
import os
from pathlib import Path

import uvicorn


def main() -> None:
    analyseur = argparse.ArgumentParser(description="Lance l'API de l'assistant.")
    analyseur.add_argument("--index", type=Path, help="dossier de l'index ChromaDB (data/chroma par défaut)")
    analyseur.add_argument("--port", type=int, default=8000)
    analyseur.add_argument(
        "--hote", default="127.0.0.1",
        help="adresse d'écoute : 127.0.0.1 (cet ordinateur seulement, par défaut) ou 0.0.0.0 dans un conteneur",
    )
    args = analyseur.parse_args()
    if args.index:
        os.environ["INDEX_CHEMIN"] = str(args.index.resolve())
    # Par défaut, 127.0.0.1 : l'API n'est accessible que depuis cet ordinateur. Dans Docker, 0.0.0.0 est
    # nécessaire pour que le port publié atteigne l'API ; c'est la publication du port qui limite l'accès.
    uvicorn.run("assistant_rag.api:app", host=args.hote, port=args.port)


if __name__ == "__main__":
    main()
