"""Compare BM25, embeddings et hybride sur des questions dont on connaît les offres attendues.

Exemples :
  python scripts/evaluer.py --questions evaluation/questions_fictives.jsonl --index data/chroma_exemple
  python scripts/evaluer.py --questions evaluation/questions.jsonl --index data/chroma

Affiche top 1, top 5 et MRR, sans puis avec filtre. Le détail par question va dans data/evaluation/
(dossier ignoré par Git : il contient des identifiants de vraies offres). Aucun LLM n'est appelé.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import chromadb

from assistant_rag.evaluation import RechercheBM25, charger_questions, classer_embeddings, evaluer, fusionner, lire_extraits
from assistant_rag.indexation import NOM_COLLECTION, EncodeurE5

RACINE = Path(__file__).resolve().parent.parent


def tableau(resultats: dict[str, dict]) -> str:
    """Tableau Markdown, prêt à coller dans le README."""
    lignes = ["| Méthode | Filtre | Top 1 | Top 5 | MRR |", "|---|---|---|---|---|"]
    for filtre, resultat in resultats.items():
        for nom, r in resultat["resume"].items():
            lignes.append(f"| {nom} | {filtre} | {r['top1']:.0%} | {r['top5']:.0%} | {r['mrr']:.2f} |")
    return "\n".join(lignes)


def par_genre(resultats: dict[str, dict]) -> str:
    """MRR selon le genre de question : « mots-clés » (mêmes mots que l'offre) ou « reformulée »."""
    lignes = ["| Méthode | Filtre | Genre | Questions | MRR |", "|---|---|---|---|---|"]
    for filtre, resultat in resultats.items():
        groupes: dict[tuple, list] = {}
        for d in resultat["details"]:
            groupes.setdefault((d["methode"], d["genre"]), []).append(d["rr"])
        for (nom, genre), rrs in groupes.items():
            lignes.append(f"| {nom} | {filtre} | {genre} | {len(rrs)} | {sum(rrs) / len(rrs):.2f} |")
    return "\n".join(lignes)


def main() -> int:
    analyseur = argparse.ArgumentParser(description="Compare les méthodes de recherche.")
    analyseur.add_argument("--questions", type=Path, required=True)
    analyseur.add_argument("--index", type=Path, required=True)
    analyseur.add_argument("--nom", help="nom du fichier de détail (par défaut : celui des questions)")
    args = analyseur.parse_args()

    if not args.index.exists():
        print(f"Index introuvable : {args.index}.", file=sys.stderr)
        return 1
    questions = charger_questions(args.questions)
    collection = chromadb.PersistentClient(path=str(args.index)).get_collection(NOM_COLLECTION, embedding_function=None)
    debut = time.perf_counter()
    bm25 = RechercheBM25(lire_extraits(collection))
    print(f"BM25 prêt sur {len(bm25.extraits)} extraits en {time.perf_counter() - debut:.1f} s.")
    encodeur = EncodeurE5()

    def hybride(question, domaine, contrat):
        return fusionner(bm25.classer(question, domaine, contrat),
                         classer_embeddings(question, collection, encodeur, domaine, contrat))

    methodes = {
        "BM25": bm25.classer,
        "Embeddings": lambda q, d, c: classer_embeddings(q, collection, encodeur, d, c),
        "Hybride (RRF)": hybride,
    }
    resultats = {"sans": evaluer(questions, methodes, avec_filtre=False),
                 "avec": evaluer(questions, methodes, avec_filtre=True)}

    print(f"\n{sum(1 for q in questions if q['pertinentes'])} questions notées ({args.questions.name})\n")
    print(tableau(resultats))
    print("\n" + par_genre(resultats))
    sortie = RACINE / "data" / "evaluation" / f"{args.nom or args.questions.stem}.json"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps(resultats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nDétail par question : {sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
