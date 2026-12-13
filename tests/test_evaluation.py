"""Tests de l'évaluation : découpage en mots, mesures, fusion RRF et recherche BM25."""

from pathlib import Path

import pytest

from assistant_rag.evaluation import (
    RechercheBM25, charger_questions, evaluer, fusionner, mesurer, mots, noter_reponse, resumer_reponses,
)

RACINE = Path(__file__).resolve().parent.parent


def test_mots_sans_accents_ni_mots_vides():
    assert mots("Développeur C++ et C# à Lyon, avec des données") == ["developpeur", "c++", "c#", "lyon", "donnees"]


def test_mesures_selon_le_rang():
    assert mesurer(["a", "b", "c"], ["a"]) == {"rang": 1, "top1": True, "top5": True, "rr": 1.0}
    assert mesurer(["a", "b", "c"], ["x", "c"]) == {"rang": 3, "top1": False, "top5": True, "rr": pytest.approx(1 / 3)}
    loin = [str(i) for i in range(20)]
    assert mesurer(loin, ["7"])["top5"] is False and mesurer(loin, ["7"])["rr"] == pytest.approx(1 / 8)
    assert mesurer(loin, ["15"])["rr"] == 0.0  # au-delà du 10e rang
    assert mesurer(loin, ["absente"]) == {"rang": None, "top1": False, "top5": False, "rr": 0.0}


def test_fusion_rrf_favorise_les_offres_bien_classees_des_deux_cotes():
    # b est 2e partout : il passe devant a et c, chacun 1er d'un seul classement
    assert fusionner(["a", "b", "x"], ["c", "b", "y"])[0] == "b"
    assert set(fusionner(["a"], ["c"])) == {"a", "c"}


EXTRAITS = [
    {"offre_id": "o1", "texte": "Alternance data engineer Airflow Spark", "domaine": "data", "type_contrat": "alternance"},
    {"offre_id": "o1", "texte": "Deuxième extrait sur Spark et PostgreSQL", "domaine": "data", "type_contrat": "alternance"},
    {"offre_id": "o2", "texte": "Stage data analyst Power BI", "domaine": "data", "type_contrat": "stage"},
    {"offre_id": "o3", "texte": "Apprenti boulanger, horaires de nuit", "domaine": "autre", "type_contrat": "alternance"},
    # Offres de remplissage : avec trop peu de textes, BM25 donne un poids nul aux mots présents dans la moitié d'entre eux
    *({"offre_id": f"r{i}", "texte": f"Vendeur en magasin {i}", "domaine": "autre", "type_contrat": "alternance"}
      for i in range(6)),
]


def test_bm25_classe_par_offre_et_respecte_les_filtres():
    bm25 = RechercheBM25(EXTRAITS)
    assert bm25.classer("Spark")[0] == "o1"
    assert bm25.classer("Spark").count("o1") == 1  # une offre n'apparaît qu'une fois
    assert bm25.classer("data", contrat="stage") == ["o2"]
    assert bm25.classer("boulanger", domaine="data") == []


def test_evaluer_ignore_les_questions_sans_reponse():
    questions = [
        {"id": "Q1", "question": "Spark", "pertinentes": ["o1"], "domaine": "data", "contrat": None, "genre": "mots-clés"},
        {"id": "Q2", "question": "cybersécurité", "pertinentes": [], "domaine": None, "contrat": None, "genre": "sans réponse"},
    ]
    resultat = evaluer(questions, {"BM25": RechercheBM25(EXTRAITS).classer}, avec_filtre=True)
    assert resultat["resume"]["BM25"] == {"questions": 1, "top1": 1.0, "top5": 1.0, "mrr": 1.0}


def test_questions_fictives_bien_formees():
    questions = charger_questions(RACINE / "evaluation" / "questions_fictives.jsonl")
    assert len(questions) == 20
    assert len({q["id"] for q in questions}) == 20
    for q in questions:
        assert q["genre"] in ("mots-clés", "reformulée", "sans réponse")
        assert all(p.startswith("fictive-") for p in q["pertinentes"])


def resultat(refus=False, citees=(), lues=(), inventees=()):
    """Sortie simplifiée de reponse.repondre."""
    return {"refus": refus, "non_appuyee": not refus and not citees, "citations_inventees": list(inventees),
            "sources_citees": [{"offre_id": o} for o in citees], "sources_lues": [{"offre_id": o} for o in lues]}


def test_note_une_reponse_avec_sources():
    q = {"id": "F06", "pertinentes": ["f6", "f11"], "genre": "reformulée"}
    note = noter_reponse(resultat(citees=["f6", "f3"], lues=["f6", "f3", "f11"]), q)
    assert note["precision_sources"] == 0.5 and note["rappel_sources"] == 0.5
    assert note["attendue_lue"] is True and note["refus"] is False


def test_resume_separe_questions_et_pieges():
    q = {"id": "F01", "pertinentes": ["f1"]}
    piege = {"id": "P01", "pertinentes": []}
    notes = [
        noter_reponse(resultat(citees=["f1"], lues=["f1"]), q),
        noter_reponse(resultat(refus=True, lues=["f2"]), q),  # refus à tort
        noter_reponse(resultat(refus=True, lues=["f7"]), piege),  # refus correct
        noter_reponse(resultat(lues=["f7"], inventees=[9]), piege),  # réponse inventée, sans source valide
    ]
    resume = resumer_reponses(notes)
    assert resume["refus_a_tort"] == 0.5
    assert resume["refus_corrects"] == 0.5
    assert resume["non_appuyees"] == 0.25
    assert resume["precision_sources"] == 1.0
    assert resume["citations_inventees"] == 1
