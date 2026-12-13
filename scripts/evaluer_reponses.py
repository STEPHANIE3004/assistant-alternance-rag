"""Évalue les réponses du LLM sur les offres fictives : refus, réponses non appuyées, sources citées.

Exemple :
  python scripts/evaluer_reponses.py

Appelle le LLM configuré dans .env (une requête par question). Le garde-fou de reponse.py refuse
tout envoi de vraie offre à un LLM en ligne : cette évaluation tourne donc sur l'index fictif.
Les réponses sont enregistrées dans evaluation/reponses_fictives.json pour être relues.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import chromadb
from dotenv import load_dotenv

from assistant_rag.evaluation import charger_questions, noter_reponse, resumer_reponses
from assistant_rag.indexation import NOM_COLLECTION, EncodeurE5
from assistant_rag.llm import ErreurLLM, depuis_env
from assistant_rag.reponse import repondre

RACINE = Path(__file__).resolve().parent.parent
QUESTIONS = [RACINE / "evaluation" / "questions_fictives.jsonl", RACINE / "evaluation" / "questions_pieges.jsonl"]


def pourcentage(valeur: float | None) -> str:
    return "—" if valeur is None else f"{valeur:.0%}"


def main() -> int:
    analyseur = argparse.ArgumentParser(description="Évalue les réponses du LLM sur les offres fictives.")
    analyseur.add_argument("--index", type=Path, default=RACINE / "data" / "chroma_exemple")
    analyseur.add_argument("--pause", type=float, default=10.0, help="secondes entre deux questions (quotas du fournisseur)")
    analyseur.add_argument("--sortie", type=Path, default=RACINE / "evaluation" / "reponses_fictives.json")
    args = analyseur.parse_args()

    load_dotenv(RACINE / ".env")
    llm = depuis_env()
    collection = chromadb.PersistentClient(path=str(args.index)).get_collection(NOM_COLLECTION, embedding_function=None)
    encodeur = EncodeurE5()
    questions = [q for chemin in QUESTIONS for q in charger_questions(chemin)]

    lignes = []
    for numero, q in enumerate(questions, 1):
        try:
            resultat = repondre(q["question"], collection, encodeur, llm, domaine=q.get("domaine"), contrat=q.get("contrat"))
        except ErreurLLM as erreur:  # EnvoiRefuse en fait partie : on s'arrête, sans rien envoyer de plus
            print(f"Arrêt à la question {q['id']} : {erreur}", file=sys.stderr)
            return 1
        note = noter_reponse(resultat, q)
        lignes.append({**note, "question": q["question"], "reponse": resultat["reponse"]})
        etat = "refus" if note["refus"] else "non appuyée" if note["non_appuyee"] else f"cite {note['sources_citees']}"
        print(f"{numero:2}/{len(questions)} {q['id']} : {etat}", flush=True)
        if numero < len(questions):
            time.sleep(args.pause)

    resume = resumer_reponses(lignes)
    print(f"\nModèle : {llm.nom}")
    print(f"Questions avec réponse : {resume['questions_avec_reponse']}")
    print(f"  refus à tort : {pourcentage(resume['refus_a_tort'])}")
    print(f"  offre attendue parmi les sources lues : {pourcentage(resume['offre_attendue_lue'])}")
    print(f"  précision des sources citées : {pourcentage(resume['precision_sources'])}")
    print(f"  rappel des sources citées : {pourcentage(resume['rappel_sources'])}")
    print(f"Questions pièges : {resume['questions_pieges']}, refus corrects : {pourcentage(resume['refus_corrects'])}")
    print(f"Réponses non appuyées (toutes questions) : {pourcentage(resume['non_appuyees'])}")
    print(f"Citations inventées : {resume['citations_inventees']}")
    args.sortie.write_text(json.dumps({"modele": llm.nom, "resume": resume, "reponses": lignes}, ensure_ascii=False, indent=1),
                           encoding="utf-8")
    print(f"\nRéponses enregistrées : {args.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
