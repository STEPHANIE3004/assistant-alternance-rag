"""Recherche des offres les plus proches d'une question."""

import chromadb

from assistant_rag.collecte import AUTRE, DOMAINES, TYPES_CONTRAT
from assistant_rag.indexation import Encodeur

EXTRAITS_PAR_OFFRE = 4  # marge : plusieurs extraits d'une même offre peuvent sortir en tête


def rechercher(
    question: str,
    collection: chromadb.Collection,
    encodeur: Encodeur,
    k: int = 5,
    domaine: str | None = None,
    contrat: str | None = None,
) -> list[dict]:
    """Renvoie les k offres les plus proches, chacune avec son meilleur extrait.

    Les filtres par domaine (data, ia, embarque, software, autre) et par contrat (alternance, stage)
    sont appliqués par ChromaDB avant le classement : on cherche alors seulement parmi ces offres.
    """
    if domaine is not None and domaine not in (*DOMAINES, AUTRE):
        raise ValueError(f"Domaine inconnu : {domaine}. Choix possibles : {', '.join((*DOMAINES, AUTRE))}.")
    if contrat is not None and contrat not in TYPES_CONTRAT:
        raise ValueError(f"Contrat inconnu : {contrat}. Choix possibles : {', '.join(TYPES_CONTRAT)}.")
    filtres = [{cle: valeur} for cle, valeur in (("domaine", domaine), ("type_contrat", contrat)) if valeur]
    where = filtres[0] if len(filtres) == 1 else {"$and": filtres} if filtres else None
    total = collection.count()
    if total == 0:
        return []
    reponse = collection.query(
        query_embeddings=[encodeur.encoder_question(question)],
        n_results=min(k * EXTRAITS_PAR_OFFRE, total),
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    offres: dict[str, dict] = {}
    for texte, meta, distance in zip(reponse["documents"][0], reponse["metadatas"][0], reponse["distances"][0]):
        # Les résultats arrivent du plus proche au moins proche : le premier extrait d'une offre est son meilleur.
        if meta["offre_id"] not in offres:
            offres[meta["offre_id"]] = {
                "offre_id": meta["offre_id"],
                "titre": meta["titre"],
                "entreprise": meta["entreprise"],
                "lieu": meta["lieu"],
                "domaine": meta["domaine"],
                "type_contrat": meta.get("type_contrat", ""),
                "url": meta["url"],
                "extrait": texte,
                "score": round(1 - distance, 4),  # similarité cosinus : 1 = sens identique
            }
    return list(offres.values())[:k]
