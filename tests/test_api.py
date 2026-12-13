"""Tests de l'API avec de faux modèles : aucun réseau, aucune clé."""

import pytest
from fastapi.testclient import TestClient

from assistant_rag.api import Services, creer_app
from test_indexation import FauxEncodeur, construire
from test_reponse import FauxLLM


class FauxLLMEnLigne(FauxLLM):
    local = False


@pytest.fixture
def services(tmp_path):
    return Services(construire(tmp_path / "chroma"), FauxEncodeur(), FauxLLMEnLigne("Linux embarqué à Strasbourg [1]."))


def client(services):
    return TestClient(creer_app(lambda: services))


def test_health(services):
    with client(services) as c:
        reponse = c.get("/health")
    assert reponse.status_code == 200
    assert reponse.json() == {
        "statut": "ok", "extraits_indexes": 19, "llm": "faux-llm", "llm_local": False, "probleme_llm": None,
    }


def test_ask_renvoie_la_reponse_et_les_sources(services):
    with client(services) as c:
        reponse = c.post("/ask", json={"question": "Yocto Linux embarqué train", "domaine": "embarque", "k": 3})
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["reponse"] == "Linux embarqué à Strasbourg [1]."
    assert corps["sources_citees"][0]["offre_id"] == "fictive-09"
    assert corps["sources_citees"][0]["url"] == "https://example.org/offres/fictive-09"
    assert all(s["domaine"] == "embarque" for s in corps["sources_lues"])
    assert not corps["non_appuyee"]


def test_ask_filtre_par_contrat(services):
    with client(services) as c:
        corps = c.post("/ask", json={"question": "données", "contrat": "stage"}).json()
    assert [s["offre_id"] for s in corps["sources_lues"]] == ["fictive-19"]


@pytest.mark.parametrize(
    "demande",
    [{"question": "a"}, {"question": "data", "domaine": "cuisine"}, {"question": "data", "contrat": "cdi"},
     {"question": "data", "k": 50}, {}],
)
def test_ask_demande_invalide(services, demande):
    with client(services) as c:
        assert c.post("/ask", json=demande).status_code == 422


def test_ask_garde_fou_vraies_offres(services, monkeypatch):
    # On fait passer les offres fictives pour de vraies offres : l'API doit refuser l'envoi.
    monkeypatch.setattr("assistant_rag.reponse.URL_FICTIVE", "https://adresse-qui-ne-correspond-pas/")
    with client(services) as c:
        reponse = c.post("/ask", json={"question": "Linux embarqué"})
    assert reponse.status_code == 403 and "Envoi refusé" in reponse.json()["detail"]
    assert services.llm.messages is None  # le LLM n'a rien reçu


def test_ask_llm_non_configure(services):
    services.llm, services.erreur_llm = None, "LLM_API_KEY est vide"
    with client(services) as c:
        assert c.get("/health").json()["probleme_llm"] == "LLM_API_KEY est vide"
        reponse = c.post("/ask", json={"question": "Linux embarqué"})
    assert reponse.status_code == 503 and "LLM_API_KEY" in reponse.json()["detail"]
