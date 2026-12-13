"""Tests de l'index et de la recherche, avec un faux modèle rapide et un vrai ChromaDB temporaire."""

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pytest

from assistant_rag import decoupage, indexation, recherche

FICHIER = Path(__file__).resolve().parent.parent / "data" / "exemple" / "offres.json"
DONNEES = json.loads(FICHIER.read_text(encoding="utf-8"))
EXTRAITS = [e for o in DONNEES["offres"] for e in decoupage.decouper_offre(o)]


class FauxEncodeur:
    """Remplace le vrai modèle : un vecteur par « sac de mots », assez pour tester la recherche."""

    nom = "faux-modele"

    def __init__(self, panne_apres=None):
        self.appels, self.panne_apres = 0, panne_apres

    def _vecteur(self, texte):
        v = np.zeros(64)
        for mot in re.findall(r"\w+", texte.lower()):
            v[int(hashlib.md5(mot.encode()).hexdigest(), 16) % 64] += 1
        return v / (np.linalg.norm(v) or 1)

    def encoder_passages(self, textes):
        self.appels += 1
        if self.panne_apres is not None and self.appels > self.panne_apres:
            raise KeyboardInterrupt  # comme un Ctrl+C au milieu du calcul
        return [self._vecteur(t) for t in textes]

    def encoder_question(self, question):
        return self._vecteur(question)


@pytest.fixture
def dossier(tmp_path):
    return tmp_path / "chroma"


def construire(dossier, encodeur=None, date_export="2026-12-13"):
    collection = indexation.ouvrir_index(dossier, encodeur or FauxEncodeur(), date_export)
    indexation.indexer(EXTRAITS, collection, encodeur or FauxEncodeur(), taille_lot=8)
    return collection


def test_indexe_tous_les_extraits(dossier):
    assert construire(dossier).count() == len(EXTRAITS)


def test_reprend_apres_une_interruption_sans_doublon(dossier):
    encodeur = FauxEncodeur(panne_apres=2)
    collection = indexation.ouvrir_index(dossier, encodeur, "2026-12-13")
    with pytest.raises(KeyboardInterrupt):
        indexation.indexer(EXTRAITS, collection, encodeur, taille_lot=8)
    assert collection.count() == 16  # les 2 lots calculés sont déjà enregistrés sur le disque

    # Nouvelle exécution, comme si on relançait le script : seuls les extraits manquants sont calculés.
    reprise = FauxEncodeur()
    collection = indexation.ouvrir_index(dossier, reprise, "2026-12-13")
    progression = []
    ajoutes = indexation.indexer(EXTRAITS, collection, reprise, taille_lot=8, progression=progression.append)
    assert ajoutes == len(EXTRAITS) - 16
    assert collection.count() == len(EXTRAITS)
    assert progression[-1] == len(EXTRAITS)


def test_index_complet_rien_a_recalculer(dossier):
    construire(dossier)
    encodeur = FauxEncodeur()
    collection = indexation.ouvrir_index(dossier, encodeur, "2026-12-13")
    assert indexation.indexer(EXTRAITS, collection, encodeur, taille_lot=8) == 0
    assert encodeur.appels == 0


def test_refuse_de_melanger_deux_exports(dossier):
    construire(dossier)
    with pytest.raises(indexation.IndexIncompatible, match="--reconstruire"):
        indexation.ouvrir_index(dossier, FauxEncodeur(), "2027-01-15")


def test_reconstruire_efface_l_ancien_index(dossier):
    construire(dossier)
    collection = indexation.ouvrir_index(dossier, FauxEncodeur(), "2027-01-15", reconstruire=True)
    assert collection.count() == 0
    assert collection.metadata["date_export"] == "2027-01-15"


def test_recherche_renvoie_des_offres_distinctes(dossier):
    collection = construire(dossier)
    resultats = recherche.rechercher("développeur", collection, FauxEncodeur(), k=5)
    ids = [r["offre_id"] for r in resultats]
    assert len(ids) == 5
    assert len(set(ids)) == 5
    assert resultats == sorted(resultats, key=lambda r: r["score"], reverse=True)


def test_recherche_trouve_la_bonne_offre(dossier):
    collection = construire(dossier)
    resultats = recherche.rechercher("Yocto Linux embarqué train", collection, FauxEncodeur(), k=3)
    assert resultats[0]["offre_id"] == "fictive-09"
    assert resultats[0]["url"] == "https://example.org/offres/fictive-09"
    assert "Yocto" in resultats[0]["extrait"]


def test_filtre_par_domaine(dossier):
    collection = construire(dossier)
    resultats = recherche.rechercher("alternance", collection, FauxEncodeur(), k=10, domaine="autre")
    assert {r["domaine"] for r in resultats} == {"autre"}
    assert len(resultats) == 3


def test_domaine_inconnu_refuse(dossier):
    collection = construire(dossier)
    with pytest.raises(ValueError, match="Domaine inconnu"):
        recherche.rechercher("alternance", collection, FauxEncodeur(), domaine="cuisine")


def test_index_vide(dossier):
    collection = indexation.ouvrir_index(dossier, FauxEncodeur(), "2026-12-13")
    assert recherche.rechercher("data", collection, FauxEncodeur()) == []


def test_filtre_par_contrat(dossier):
    collection = construire(dossier)
    stages = recherche.rechercher("données", collection, FauxEncodeur(), k=10, contrat="stage")
    assert [o["offre_id"] for o in stages] == ["fictive-19"]
    alternances = recherche.rechercher("données", collection, FauxEncodeur(), k=30, contrat="alternance")
    assert len(alternances) == 18 and all(o["type_contrat"] == "alternance" for o in alternances)


def test_filtres_domaine_et_contrat_ensemble(dossier):
    collection = construire(dossier)
    assert recherche.rechercher("données", collection, FauxEncodeur(), k=10, domaine="ia", contrat="stage") == []
    resultat = recherche.rechercher("données", collection, FauxEncodeur(), k=10, domaine="data", contrat="stage")
    assert [o["offre_id"] for o in resultat] == ["fictive-19"]


def test_contrat_inconnu_refuse(dossier):
    with pytest.raises(ValueError, match="Contrat inconnu"):
        recherche.rechercher("x", construire(dossier), FauxEncodeur(), contrat="cdi")


def test_metadonnees_mises_a_jour_sans_recalcul(dossier):
    """Un nouveau champ de métadonnée ne doit pas obliger à recalculer les vecteurs."""
    anciens = [{**e, "metadonnees": {c: v for c, v in e["metadonnees"].items() if c != "type_contrat"}} for e in EXTRAITS]
    collection = indexation.ouvrir_index(dossier, FauxEncodeur(), "2026-12-13")
    indexation.indexer(anciens, collection, FauxEncodeur(), taille_lot=8)
    encodeur = FauxEncodeur()
    assert indexation.indexer(EXTRAITS, collection, encodeur, taille_lot=8) == 0
    assert encodeur.appels == 0  # aucun vecteur recalculé
    metas = collection.get(include=["metadatas"])["metadatas"]
    assert all("type_contrat" in m for m in metas)
