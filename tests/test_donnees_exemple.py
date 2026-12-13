"""Vérifie que les offres fictives du dépôt ont le même format que les vraies."""

import json
from pathlib import Path

from assistant_rag import collecte
from test_collecte import offre_api

FICHIER = Path(__file__).resolve().parent.parent / "data" / "exemple" / "offres.json"
OFFRES = json.loads(FICHIER.read_text(encoding="utf-8"))["offres"]


def test_meme_format_que_les_vraies_offres():
    champs = list(collecte.convertir(offre_api(), "software"))
    assert all(list(offre) == champs for offre in OFFRES)


def test_offres_distinctes_dans_tous_les_domaines():
    assert len(OFFRES) == 19
    assert len(collecte.sans_doublons(OFFRES)) == 19
    assert {offre["domaine"] for offre in OFFRES} == {*collecte.DOMAINES, collecte.AUTRE}


def test_les_domaines_respectent_les_regles_de_classement():
    for offre in OFFRES:
        assert (collecte.classer(offre["titre"]) or collecte.AUTRE) == offre["domaine"], offre["titre"]


def test_offres_clairement_fictives():
    for offre in OFFRES:
        assert offre["source"] == "Offre fictive"
        assert offre["url"].startswith("https://example.org/")


def test_le_type_de_contrat_respecte_la_regle():
    for offre in OFFRES:
        assert collecte.classer_contrat(offre["titre"]) == offre["type_contrat"], offre["titre"]
    assert {offre["type_contrat"] for offre in OFFRES} == set(collecte.TYPES_CONTRAT)
