"""Évaluation de la recherche : mots-clés (BM25), embeddings, et hybride (fusion des deux classements).

On mesure si les offres attendues pour chaque question sortent en tête, au niveau de l'offre
(une offre est classée selon son meilleur extrait). Aucun LLM n'intervient ici.
"""

import json
import re
import unicodedata
from collections.abc import Callable, Sequence
from pathlib import Path

import chromadb
from rank_bm25 import BM25Okapi

from assistant_rag.indexation import Encodeur
from assistant_rag.recherche import rechercher

PROFONDEUR = 50  # nombre d'offres classées par chaque méthode (assez pour la fusion et le MRR)
K_RRF = 60  # constante habituelle de la fusion RRF : atténue l'écart entre le 1er et le 2e rang
RANG_MAX_MRR = 10  # au-delà du 10e rang, une offre trouvée compte pour 0
LOT_LECTURE = 5000  # extraits lus par appel à ChromaDB (au-delà, SQLite refuse la requête)

# Mots trop courants pour aider BM25 : ils apparaissent dans presque toutes les offres ou questions.
MOTS_VIDES = set(
    """a au aux avec ce ces dans de des du elle en et eux il je la le les leur lui ma mais me meme mes moi mon ne
    nos notre nous on ou par pas pour qu que qui sa se ses son sur ta te tes toi ton tu un une vos votre vous
    c d j l n s t y est sont ete etre avoir ont as quel quelle quels quelles quoi comment ou
    propose proposees proposes offre offres alternance alternances alternant alternante
    h f hf poste je cherche cherche""".split()
)

Classement = list[str]  # identifiants d'offres, du plus pertinent au moins pertinent


def charger_questions(chemin: Path) -> list[dict]:
    """Lit un fichier JSONL : une question par ligne, avec ses offres attendues."""
    with open(chemin, encoding="utf-8") as fichier:
        return [json.loads(ligne) for ligne in fichier if ligne.strip()]


def mots(texte: str) -> list[str]:
    """Découpe un texte en mots pour BM25 : minuscules, sans accents, sans mots vides.

    « C++ » et « C# » sont gardés tels quels. Les mots d'une lettre sont retirés (l', d', c'...),
    y compris le langage C : c'est une limite connue de BM25 sur ce genre de mot.
    """
    texte = unicodedata.normalize("NFKD", texte.lower())
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return [m for m in re.findall(r"[a-z0-9]+(?:\+\+|#)?", texte) if len(m) > 1 and m not in MOTS_VIDES]


def lire_extraits(collection: chromadb.Collection) -> list[dict]:
    """Lit tous les extraits de l'index (texte et métadonnées), par lots."""
    extraits, debut = [], 0
    while True:
        lot = collection.get(limit=LOT_LECTURE, offset=debut, include=["documents", "metadatas"])
        if not lot["ids"]:
            return extraits
        for texte, meta in zip(lot["documents"], lot["metadatas"]):
            extraits.append({"texte": texte, **meta})
        debut += LOT_LECTURE


class RechercheBM25:
    """Recherche par mots-clés : BM25 sur les mêmes extraits que les embeddings, pour une comparaison juste."""

    def __init__(self, extraits: Sequence[dict]):
        self.extraits = list(extraits)
        self.bm25 = BM25Okapi([mots(e["texte"]) for e in self.extraits])

    def classer(self, question: str, domaine: str | None = None, contrat: str | None = None) -> Classement:
        scores = self.bm25.get_scores(mots(question))
        meilleur: dict[str, float] = {}
        for extrait, score in zip(self.extraits, scores):
            if score <= 0 or (domaine and extrait["domaine"] != domaine):
                continue
            if contrat and extrait.get("type_contrat") != contrat:
                continue
            offre = extrait["offre_id"]
            meilleur[offre] = max(score, meilleur.get(offre, 0.0))
        return sorted(meilleur, key=meilleur.get, reverse=True)[:PROFONDEUR]


def classer_embeddings(
    question: str, collection: chromadb.Collection, encodeur: Encodeur, domaine=None, contrat=None
) -> Classement:
    """Recherche par le sens (embeddings) : la même fonction que celle de l'assistant."""
    return [o["offre_id"] for o in rechercher(question, collection, encodeur, PROFONDEUR, domaine, contrat)]


def fusionner(*classements: Classement, k: int = K_RRF) -> Classement:
    """Fusion RRF (Reciprocal Rank Fusion) : chaque offre reçoit 1 / (k + rang) dans chaque classement.

    Elle n'utilise que les rangs : pas besoin de rendre comparables un score BM25 et une similarité cosinus.
    """
    scores: dict[str, float] = {}
    for classement in classements:
        for rang, offre in enumerate(classement, 1):
            scores[offre] = scores.get(offre, 0.0) + 1 / (k + rang)
    return sorted(scores, key=scores.get, reverse=True)[:PROFONDEUR]


def mesurer(classement: Classement, pertinentes: Sequence[str]) -> dict:
    """Top 1 : la 1re offre est attendue. Top 5 : au moins une offre attendue dans les 5 premières.
    RR : 1 / rang de la première offre attendue (0 au-delà du 10e rang) ; sa moyenne donne le MRR."""
    attendues = set(pertinentes)
    rang = next((i for i, offre in enumerate(classement, 1) if offre in attendues), None)
    return {
        "rang": rang,
        "top1": rang == 1,
        "top5": rang is not None and rang <= 5,
        "rr": 1 / rang if rang and rang <= RANG_MAX_MRR else 0.0,
    }


def evaluer(
    questions: Sequence[dict],
    methodes: dict[str, Callable[[str, str | None, str | None], Classement]],
    avec_filtre: bool,
) -> dict:
    """Applique chaque méthode à chaque question (qui a une réponse) et moyenne les mesures.

    Avec filtre, la recherche se limite au domaine et au type de contrat notés pour la question.
    """
    details, resume = [], {}
    a_noter = [q for q in questions if q["pertinentes"]]
    for nom, classer in methodes.items():
        lignes = []
        for q in a_noter:
            domaine, contrat = (q.get("domaine"), q.get("contrat")) if avec_filtre else (None, None)
            classement = classer(q["question"], domaine, contrat)
            mesure = mesurer(classement, q["pertinentes"])
            lignes.append(mesure)
            details.append({"methode": nom, "id": q["id"], "genre": q.get("genre"), "top": classement[:5], **mesure})
        n = len(lignes) or 1
        resume[nom] = {
            "questions": len(lignes),
            "top1": sum(m["top1"] for m in lignes) / n,
            "top5": sum(m["top5"] for m in lignes) / n,
            "mrr": sum(m["rr"] for m in lignes) / n,
        }
    return {"resume": resume, "details": details}


# --- Réponses du LLM (étape 5b) ---------------------------------------------------------------------


def noter_reponse(resultat: dict, question: dict) -> dict:
    """Note une réponse de l'assistant (sortie de reponse.repondre) par rapport aux offres attendues.

    - Question avec réponse : refuser est une erreur ; les sources citées doivent être des offres attendues.
    - Question sans réponse (piège) : seul le refus est correct ; toute autre réponse est inventée.
    """
    attendues = set(question["pertinentes"])
    citees = [s["offre_id"] for s in resultat["sources_citees"]]
    lues = {s["offre_id"] for s in resultat["sources_lues"]}
    note = {
        "id": question["id"],
        "genre": question.get("genre"),
        "avec_reponse": bool(attendues),
        "refus": resultat["refus"],
        "non_appuyee": resultat["non_appuyee"],
        "citations_inventees": len(resultat["citations_inventees"]),
        "attendue_lue": bool(attendues & lues) if attendues else None,
        "sources_citees": citees,
    }
    if attendues and citees:
        note["precision_sources"] = sum(c in attendues for c in citees) / len(citees)
        note["rappel_sources"] = len(attendues & set(citees)) / len(attendues)
    return note


def resumer_reponses(notes: list[dict]) -> dict:
    """Moyennes des notes, séparément pour les questions avec réponse et pour les questions pièges."""
    avec = [n for n in notes if n["avec_reponse"]]
    sans = [n for n in notes if not n["avec_reponse"]]
    citant = [n for n in avec if "precision_sources" in n]

    def part(liste, cle):
        return sum(bool(n[cle]) for n in liste) / len(liste) if liste else None

    return {
        "questions_avec_reponse": len(avec),
        "refus_a_tort": part(avec, "refus"),
        "non_appuyees": part(avec + sans, "non_appuyee"),
        "precision_sources": sum(n["precision_sources"] for n in citant) / len(citant) if citant else None,
        "rappel_sources": sum(n["rappel_sources"] for n in citant) / len(citant) if citant else None,
        "offre_attendue_lue": part(avec, "attendue_lue"),
        "citations_inventees": sum(n["citations_inventees"] for n in notes),
        "questions_pieges": len(sans),
        "refus_corrects": part(sans, "refus"),
    }
