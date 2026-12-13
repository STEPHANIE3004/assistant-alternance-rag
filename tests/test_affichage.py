"""Tests des cartes de l'interface, en particulier contre l'injection de HTML."""

import pytest

from assistant_rag.affichage import carte, lien_sur, ville

SOURCE = {"numero": 1, "titre": "Alternance Data", "entreprise": "Fictiva", "lieu": "75013 Paris",
          "domaine": "data", "type_contrat": "alternance", "url": "https://example.org/offres/fictive-01"}


@pytest.mark.parametrize(
    "lieu, attendu",
    [("75013 Paris", "Paris"), ("1 Rue Gutenberg 56550 Belz", "Belz"), ("Lyon", "Lyon"), ("", "Lieu non précisé")],
)
def test_ville(lieu, attendu):
    assert ville(lieu) == attendu


def test_carte_contient_les_informations_et_le_lien():
    html = carte(SOURCE)
    assert 'href="https://example.org/offres/fictive-01"' in html and 'target="_blank"' in html
    for texte in ("Alternance Data", "Fictiva", "Paris", "Data", "alternance"):
        assert texte in html


def test_carte_echappe_le_texte_des_offres():
    html = carte({**SOURCE, "titre": '<script>alert("x")</script>', "entreprise": '"><img src=x onerror=alert(1)>'})
    assert "<script>" not in html and "<img" not in html
    assert "&lt;script&gt;" in html


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x", "", None])
def test_lien_dangereux_remplace(url):
    assert lien_sur(url) == "#"
