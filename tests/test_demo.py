"""Tests du mode démo : quota de questions et index fictif construit au démarrage."""

from assistant_rag.demo import Quota, preparer_index_fictif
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
