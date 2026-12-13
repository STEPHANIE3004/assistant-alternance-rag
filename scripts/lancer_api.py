"""Lance l'API sur http://localhost:8000 (documentation interactive : /docs).

Exemples :
    python scripts/lancer_api.py                                  # vraies offres (data/chroma)
    python scripts/lancer_api.py --index data/chroma_exemple      # offres fictives, pour la démo
"""

import argparse
import os
from pathlib import Path

import uvicorn


def main() -> None:
    analyseur = argparse.ArgumentParser(description="Lance l'API de l'assistant.")
    analyseur.add_argument("--index", type=Path, help="dossier de l'index ChromaDB (data/chroma par défaut)")
    analyseur.add_argument("--port", type=int, default=8000)
    args = analyseur.parse_args()
    if args.index:
        os.environ["INDEX_CHEMIN"] = str(args.index.resolve())
    # 127.0.0.1 : l'API n'est accessible que depuis cet ordinateur.
    uvicorn.run("assistant_rag.api:app", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
