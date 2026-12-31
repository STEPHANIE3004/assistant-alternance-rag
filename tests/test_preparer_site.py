import importlib.util
import json
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("preparer_site", RACINE / "scripts" / "preparer_site.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
EXEMPLE = json.loads((RACINE / "data" / "exemple" / "offres.json").read_text(encoding="utf-8"))


def test_garde_seulement_les_alternances_tech():
    site = module.preparer(EXEMPLE)
    assert len(site["offres"]) == 15
    assert {o["domaine"] for o in site["offres"]} == set(module.DOMAINES)
    assert all(o["type_contrat"] == "alternance" for o in site["offres"])
    assert site["meta"]["fictif"] is True


def test_une_vraie_offre_retire_la_mention_fictive():
    offre = {**EXEMPLE["offres"][0], "source": "La bonne alternance"}
    assert module.preparer({"meta": {}, "offres": [offre]})["meta"]["fictif"] is False


def test_refuse_une_collecte_vide():
    with pytest.raises(ValueError):
        module.preparer({"meta": {}, "offres": []})
