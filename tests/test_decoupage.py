"""Tests du découpage des offres en extraits."""

import json
from pathlib import Path

from assistant_rag import decoupage

EXEMPLES = json.loads(
    (Path(__file__).resolve().parent.parent / "data" / "exemple" / "offres.json").read_text(encoding="utf-8")
)["offres"]


def offre(**modifs):
    return EXEMPLES[0] | modifs


def test_texte_court_non_decoupe():
    assert decoupage.decouper_texte("Un texte court.", taille=100) == ["Un texte court."]


def test_coupe_de_preference_en_fin_de_paragraphe():
    texte = "A" * 60 + "\n" + "B" * 60
    assert decoupage.decouper_texte(texte, taille=100, chevauchement=0) == ["A" * 60, "B" * 60]


def test_coupe_en_fin_de_phrase_sans_couper_les_mots():
    texte = " ".join(f"Phrase numéro {i} sur les missions." for i in range(40))
    morceaux = decoupage.decouper_texte(texte, taille=200, chevauchement=40)
    assert all(len(m) <= 200 for m in morceaux)
    assert all(m.endswith(".") for m in morceaux[:-1])
    assert all(m.split()[0][0].isupper() or m.split()[0][0].isalnum() for m in morceaux)
    mots = set(texte.split())
    assert all(set(m.split()) <= mots for m in morceaux)  # aucun mot coupé en deux


def test_chevauchement_entre_morceaux():
    texte = " ".join(f"mot{i}" for i in range(300))
    a, b, *_ = decoupage.decouper_texte(texte, taille=200, chevauchement=50)
    assert a.split()[-1] in b.split()[:15]


def test_mot_plus_long_que_la_taille():
    morceaux = decoupage.decouper_texte("x" * 250, taille=100, chevauchement=20)
    assert "".join(morceaux).count("x") >= 250
    assert all(len(m) <= 100 for m in morceaux)


def test_premier_extrait_contient_la_fiche():
    premier = decoupage.decouper_offre(EXEMPLES[0])[0]
    for info in ("Alternance Data Analyst", "Fictiva Énergie", "75013 Paris", "12 mois", "06/09/2027", "hybride"):
        assert info in premier["texte"]


def test_extraits_suivants_rappellent_l_offre():
    longue = offre(description="Missions détaillées. " * 200)
    extraits = decoupage.decouper_offre(longue)
    assert len(extraits) > 2
    for extrait in extraits[1:]:
        assert extrait["texte"].startswith("Offre : Alternance Data Analyst - Tableaux de bord — Fictiva Énergie — ")


def test_identifiants_et_metadonnees():
    extraits = decoupage.decouper_offre(offre(description="Texte. " * 300))
    assert [e["id"] for e in extraits] == [f"fictive-01#{n}" for n in range(len(extraits))]
    meta = extraits[0]["metadonnees"]
    assert meta["offre_id"] == "fictive-01"
    assert meta["domaine"] == "data"
    assert meta["url"] == "https://example.org/offres/fictive-01"
    # ChromaDB refuse les valeurs vides (None) dans les métadonnées.
    assert all(v is not None for e in extraits for v in e["metadonnees"].values())


def test_offre_aux_champs_vides():
    vide = offre(
        entreprise=None, secteur=None, debut=None, duree_mois=None, teletravail=None, diplome=None,
        presentation_entreprise="", competences_attendues=[], competences_a_acquerir=[], conditions_acces=[],
        date_publication=None,
    )
    extraits = decoupage.decouper_offre(vide)
    assert len(extraits) == 1
    assert "None" not in extraits[0]["texte"]
    assert extraits[0]["metadonnees"]["entreprise"] == ""


def test_extraits_assez_courts_pour_le_modele():
    """Le modèle lit au plus 512 jetons (environ 1 500 caractères en français) : au-delà, la fin est ignorée."""
    for o in EXEMPLES + [offre(description="Une très longue description. " * 500)]:
        assert all(len(e["texte"]) <= decoupage.TAILLE_MAX_EXTRAIT for e in decoupage.decouper_offre(o))
    assert decoupage.TAILLE_MAX_EXTRAIT <= 1500
