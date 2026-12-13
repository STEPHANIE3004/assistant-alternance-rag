"""Découpe les offres, calcule leurs embeddings et les range dans l'index ChromaDB.

Exemples :
    python scripts/indexer.py                                   # vraies offres → data/chroma
    python scripts/indexer.py --source data/exemple/offres.json --index data/chroma_exemple

Le calcul peut être interrompu (Ctrl+C) : relancer la même commande reprend là où il s'était arrêté.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from assistant_rag.decoupage import decouper_offre
from assistant_rag.indexation import EncodeurE5, IndexIncompatible, indexer, ouvrir_index

RACINE = Path(__file__).resolve().parent.parent


def main() -> int:
    analyseur = argparse.ArgumentParser(description="Construit l'index de recherche des offres.")
    analyseur.add_argument("--source", type=Path, default=RACINE / "data" / "brut" / "offres.json")
    analyseur.add_argument("--index", type=Path, default=RACINE / "data" / "chroma")
    analyseur.add_argument("--reconstruire", action="store_true", help="efface l'index existant avant de commencer")
    args = analyseur.parse_args()

    if not args.source.exists():
        print(f"Fichier introuvable : {args.source}. Lance d'abord scripts/recuperer_offres.py.", file=sys.stderr)
        return 1
    donnees = json.loads(args.source.read_text(encoding="utf-8"))
    extraits = [extrait for offre in donnees["offres"] for extrait in decouper_offre(offre)]
    print(f"{len(donnees['offres'])} offres découpées en {len(extraits)} extraits.")

    print("Chargement du modèle...")
    encodeur = EncodeurE5()
    try:
        collection = ouvrir_index(args.index, encodeur, donnees["meta"].get("date_export"), args.reconstruire)
    except IndexIncompatible as erreur:
        print(erreur, file=sys.stderr)
        return 1
    if collection.count():
        print(f"Reprise : {collection.count()} extraits déjà dans l'index.")

    debut, deja_la = time.monotonic(), collection.count()

    def afficher(fait: int) -> None:
        calcules = collection.count() - deja_la
        ecoule = time.monotonic() - debut
        reste = (len(extraits) - fait) * ecoule / calcules if calcules else 0
        print(f"\r{fait}/{len(extraits)} extraits ({fait / len(extraits):.0%}), reste environ {reste / 60:.0f} min ",
              end="", flush=True)

    try:
        ajoutes = indexer(extraits, collection, encodeur, progression=afficher)
    except KeyboardInterrupt:
        print(f"\nInterrompu : {collection.count()} extraits sont enregistrés. Relance la même commande pour reprendre.")
        return 130
    duree = time.monotonic() - debut
    print(f"\nTerminé : {ajoutes} extraits calculés en {duree / 60:.1f} min, {collection.count()} dans l'index.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
