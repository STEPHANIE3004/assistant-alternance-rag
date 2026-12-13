"""Pose une question à l'assistant et affiche la réponse avec ses sources.

Exemple : python scripts/demander.py "Quelles alternances en data analyse à Paris ?" --domaine data
Le fournisseur du LLM se choisit dans le fichier .env (voir .env.example).
"""

import argparse
import os
import sys
from pathlib import Path

import chromadb
from dotenv import load_dotenv

from assistant_rag.collecte import AUTRE, DOMAINES, TYPES_CONTRAT
from assistant_rag.indexation import NOM_COLLECTION, EncodeurE5
from assistant_rag.llm import ErreurLLM, depuis_env
from assistant_rag.reponse import repondre

RACINE = Path(__file__).resolve().parent.parent


def main() -> int:
    analyseur = argparse.ArgumentParser(description="Pose une question sur les offres d'alternance.")
    analyseur.add_argument("question")
    analyseur.add_argument("--domaine", choices=[*DOMAINES, AUTRE], help="ne chercher que dans ce domaine")
    analyseur.add_argument("--contrat", choices=TYPES_CONTRAT, help="alternance ou stage")
    analyseur.add_argument("-k", type=int, default=5, help="nombre d'offres données au LLM (5 par défaut)")
    analyseur.add_argument("--index", type=Path, default=RACINE / "data" / "chroma")
    args = analyseur.parse_args()

    load_dotenv(RACINE / ".env")
    if not args.index.exists():
        print(f"Index introuvable : {args.index}. Lance d'abord scripts/indexer.py.", file=sys.stderr)
        return 1
    try:
        llm = depuis_env()
        collection = chromadb.PersistentClient(path=str(args.index)).get_collection(NOM_COLLECTION, embedding_function=None)
        resultat = repondre(
            args.question, collection, EncodeurE5(), llm, args.k, args.domaine, args.contrat,
            offres_reelles_autorisees=os.environ.get("LLM_OFFRES_REELLES", "").strip().lower() == "oui",
        )
    except ErreurLLM as erreur:
        print(erreur, file=sys.stderr)
        return 1

    print("\n" + resultat["reponse"] + "\n")
    for source in resultat["sources_citees"]:
        print(f"[{source['numero']}] {source['titre']} — {source['entreprise']} — {source['lieu']}\n    {source['url']}")
    if resultat["citations_inventees"]:
        print(f"\nAttention : la réponse cite des offres qui n'existent pas : {resultat['citations_inventees']}")
    if resultat["non_appuyee"]:
        print("\nAttention : cette réponse ne cite aucune offre, elle n'est appuyée par aucune source.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
