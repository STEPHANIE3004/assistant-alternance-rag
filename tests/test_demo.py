"""Tests du mode démo : quota de questions et index fictif construit au démarrage."""

from assistant_rag.demo import Quota, preparer_index_demo, preparer_index_fictif
import json

from test_indexation import FauxEncodeur


class Horloge:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_quota_bloque_puis_libere_avec_le_temps():
    horloge = Horloge()
    quota = Quota(maximum=2, fenetre=60, horloge=horloge)
    assert quota.prendre() and quota.prendre()
    assert not quota.prendre()
    horloge.t = 30
    assert quota.attente() == 30
    horloge.t = 61  # les deux premières questions sortent de la fenêtre
    assert quota.attente() == 0
    assert quota.prendre()


def test_index_fictif_construit_une_seule_fois(tmp_path):
    encodeur = FauxEncodeur()
    collection = preparer_index_fictif(encodeur, tmp_path / "chroma")
    total = collection.count()
    assert total >= 19
    appels = encodeur.appels
    assert preparer_index_fictif(encodeur, tmp_path / "chroma").count() == total
    assert encodeur.appels == appels  # rien n'est recalculé au second démarrage
    ids = collection.get(include=["metadatas"])["metadatas"]
    assert all(m["url"].startswith("https://example.org/") for m in ids)  # seulement des offres fictives


def test_index_de_la_page_altia_suit_la_collecte(tmp_path):
    from assistant_rag.demo import OFFRES_FICTIVES

    offres = json.loads(OFFRES_FICTIVES.read_text(encoding="utf-8"))["offres"][:3]
    source, dossier, encodeur = tmp_path / "offres.json", tmp_path / "chroma", FauxEncodeur()

    def ecrire(date, liste, fictif):
        source.write_text(json.dumps({"meta": {"date_export": date, "fictif": fictif}, "offres": liste}), encoding="utf-8")

    ecrire("2027-01-04T02:00:00.000Z", offres, True)
    collection, infos = preparer_index_demo(encodeur, source, dossier)
    assert infos == {"nombre": 3, "fictif": True, "date": "04/01/2027"}
    ecrire("2027-01-05T02:00:00.000Z", offres[:1], False)
    collection, infos = preparer_index_demo(encodeur, source, dossier)
    presentes = {m["offre_id"] for m in collection.get(include=["metadatas"])["metadatas"]}
    assert presentes == {offres[0]["id"]}  # les offres retirées de la collecte disparaissent de l'index
    assert infos["fictif"] is False
