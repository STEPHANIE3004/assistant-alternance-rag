"""Cherche les offres les plus proches d'une question, sans LLM (pour tester l'index).

Exemple : python scripts/rechercher.py "alternance data analyst avec Power BI" --domaine data
"""

import argparse
import sys
from pathlib import Path

import chromadb

from assistant_rag.collecte import AUTRE, DOMAINES, TYPES_CONTRAT
from assistant_rag.indexation import NOM_COLLECTION, EncodeurE5
from assistant_rag.recherche import rechercher

RACINE = Path(__file__).resolve().parent.parent


def main() -> int:
    analyseur = argparse.ArgumentParser(description="Cherche des offres dans l'index.")
    analyseur.add_argument("question")
    analyseur.add_argument("--domaine", choices=[*DOMAINES, AUTRE], help="ne chercher que dans ce domaine")
    analyseur.add_argument("--contrat", choices=TYPES_CONTRAT, help="alternance ou stage")
    analyseur.add_argument("-k", type=int, default=5, help="nombre d'offres à afficher (5 par défaut)")
    analyseur.add_argument("--index", type=Path, default=RACINE / "data" / "chroma")
    args = analyseur.parse_args()

    if not args.index.exists():
        print(f"Index introuvable : {args.index}. Lance d'abord scripts/indexer.py.", file=sys.stderr)
        return 1
    collection = chromadb.PersistentClient(path=str(args.index)).get_collection(NOM_COLLECTION, embedding_function=None)
    for rang, offre in enumerate(rechercher(args.question, collection, EncodeurE5(), args.k, args.domaine, args.contrat), 1):
        print(f"\n{rang}. {offre['titre']} — {offre['entreprise']} — {offre['lieu']}")
        print(f"   domaine : {offre['domaine']} | {offre['type_contrat']} | score : {offre['score']} | {offre['url']}")
        print("   " + offre["extrait"][:300].replace("\n", " ") + "...")
    return 0


if __name__ == "__main__":
    sys.exit(main())
