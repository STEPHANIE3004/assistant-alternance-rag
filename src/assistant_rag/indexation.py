"""Calcul des embeddings et index ChromaDB, qu'on peut interrompre et reprendre.

Un embedding est un vecteur de 384 nombres qui résume le sens d'un texte : deux textes proches ont des
vecteurs proches. ChromaDB enregistre ces vecteurs sur le disque et retrouve vite les plus proches.

Reprise après interruption : les extraits sont ajoutés par lots, chaque lot est écrit sur le disque dès
qu'il est calculé, et une nouvelle exécution saute les extraits déjà présents.
"""

import os
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

import chromadb

from assistant_rag.decoupage import VERSION_DECOUPAGE

MODELE = "intfloat/multilingual-e5-small"  # gratuit (licence MIT), multilingue, assez léger pour un CPU
NOM_COLLECTION = "offres"
TAILLE_LOT = 64


class Encodeur(Protocol):
    """Ce que l'index attend d'un modèle : le vrai, ou un faux modèle dans les tests."""

    nom: str

    def encoder_passages(self, textes: Sequence[str]) -> Sequence[Sequence[float]]: ...

    def encoder_question(self, question: str) -> Sequence[float]: ...


class EncodeurE5:
    """Le modèle e5 attend un préfixe : « passage: » pour les extraits, « query: » pour les questions."""

    def __init__(self, nom: str = MODELE):
        import torch  # import tardif : charger PyTorch prend plusieurs secondes
        from sentence_transformers import SentenceTransformer

        torch.set_num_threads(os.cpu_count() or 1)  # tous les cœurs : environ 15 % plus rapide ici
        self.nom = nom
        self.modele = SentenceTransformer(nom, device="cpu")

    def encoder_passages(self, textes: Sequence[str]) -> list[list[float]]:
        vecteurs = self.modele.encode([f"passage: {t}" for t in textes], batch_size=16, normalize_embeddings=True)
        return vecteurs.tolist()

    def encoder_question(self, question: str) -> list[float]:
        return self.modele.encode(f"query: {question}", normalize_embeddings=True).tolist()


class IndexIncompatible(Exception):
    """L'index existant a été construit avec d'autres données, un autre modèle ou un autre découpage."""


def ouvrir_index(
    dossier: Path, encodeur: Encodeur, date_export: str | None, reconstruire: bool = False
) -> chromadb.Collection:
    """Ouvre l'index (ou le crée) et vérifie qu'il correspond aux données et au modèle actuels."""
    attendu = {"modele": encodeur.nom, "decoupage": VERSION_DECOUPAGE, "date_export": date_export or "inconnue"}
    client = chromadb.PersistentClient(path=str(dossier))
    if reconstruire and NOM_COLLECTION in [c.name for c in client.list_collections()]:
        # On passe par ChromaDB plutôt que d'effacer le dossier : sous Windows, un fichier ouvert ne s'efface pas.
        client.delete_collection(NOM_COLLECTION)
    collection = client.get_or_create_collection(
        NOM_COLLECTION,
        metadata=attendu,
        configuration={"hnsw": {"space": "cosine"}},  # similarité cosinus, adaptée aux vecteurs normalisés
        embedding_function=None,  # les vecteurs viennent de notre modèle, pas de celui de ChromaDB
    )
    actuel = {cle: (collection.metadata or {}).get(cle) for cle in attendu}
    if actuel != attendu:
        raise IndexIncompatible(
            f"L'index de {dossier} ne correspond pas aux données actuelles ({actuel} au lieu de {attendu}). "
            "Relance avec --reconstruire pour le refaire."
        )
    return collection


def indexer(
    extraits: Sequence[dict],
    collection: chromadb.Collection,
    encodeur: Encodeur,
    taille_lot: int = TAILLE_LOT,
    progression: Callable[[int], None] = lambda fait: None,
) -> int:
    """Ajoute les extraits absents de l'index, lot par lot. Renvoie le nombre d'extraits ajoutés.

    Les extraits déjà présents gardent leur vecteur, mais leurs métadonnées sont mises à jour si elles
    ont changé (un nouveau champ de filtre, par exemple) : inutile de tout recalculer pour si peu.
    """
    ajoutes = 0
    for debut in range(0, len(extraits), taille_lot):
        lot = extraits[debut : debut + taille_lot]
        presents = collection.get(ids=[e["id"] for e in lot], include=["metadatas"])
        deja_la = dict(zip(presents["ids"], presents["metadatas"]))
        a_jour = [e for e in lot if e["id"] in deja_la and deja_la[e["id"]] != e["metadonnees"]]
        if a_jour:
            collection.update(ids=[e["id"] for e in a_jour], metadatas=[e["metadonnees"] for e in a_jour])
        manquants = [e for e in lot if e["id"] not in deja_la]
        if manquants:
            collection.add(
                ids=[e["id"] for e in manquants],
                embeddings=encodeur.encoder_passages([e["texte"] for e in manquants]),
                documents=[e["texte"] for e in manquants],
                metadatas=[e["metadonnees"] for e in manquants],
            )
            ajoutes += len(manquants)
        progression(debut + len(lot))
    return ajoutes
