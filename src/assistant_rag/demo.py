"""Mode démo de l'interface : tout tourne dans le même programme, sans API.

Il sert à la démo en ligne (Streamlit Community Cloud), où seule l'interface peut tourner. Les offres
sont celles de la page Altia (site/offres.json) : les deux pages montrent donc la même chose. Si ce
fichier contient de vraies offres, le garde-fou de reponse.py demande LLM_OFFRES_REELLES=oui.

La clé du LLM est celle du propriétaire de la démo : un quota limite le nombre de questions, pour
qu'un visiteur ne puisse pas épuiser les limites gratuites du fournisseur.
"""

import json
import os
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import chromadb
import httpx

from assistant_rag.decoupage import decouper_offre
from assistant_rag.indexation import Encodeur, IndexIncompatible, indexer, ouvrir_index

RACINE = Path(__file__).resolve().parents[2]
OFFRES_FICTIVES = RACINE / "data" / "exemple" / "offres.json"
INDEX_FICTIF = RACINE / "data" / "chroma_exemple"
OFFRES_SITE = RACINE / "site" / "offres.json"
OFFRES_EN_LIGNE = "https://stephanie3004.github.io/assistant-alternance-rag/offres.json"
INDEX_SITE = RACINE / "data" / "chroma_site"

QUESTIONS_PAR_SESSION = 5  # par visiteur (onglet du navigateur)
QUESTIONS_PAR_HEURE = 30  # pour tous les visiteurs ensemble ; Groq gratuit en accepte 1 000 par jour


def preparer_index_fictif(encodeur: Encodeur, dossier: Path = INDEX_FICTIF) -> chromadb.Collection:
    """Ouvre l'index des offres fictives, et le construit s'il manque (quelques secondes)."""
    donnees = json.loads(OFFRES_FICTIVES.read_text(encoding="utf-8"))
    collection = ouvrir_index(dossier, encodeur, donnees["meta"].get("date_export"))
    extraits = [extrait for offre in donnees["offres"] for extrait in decouper_offre(offre)]
    if collection.count() < len(extraits):
        indexer(extraits, collection, encodeur)
    return collection


def preparer_index_demo(
    encodeur: Encodeur, source: Path = OFFRES_SITE, dossier: Path = INDEX_SITE
) -> tuple[chromadb.Collection, dict]:
    """Index des offres de la page Altia, reconstruit quand la collecte change, et ce qu'il faut en dire."""
    donnees = json.loads(source.read_text(encoding="utf-8"))
    meta, offres = donnees["meta"], donnees["offres"]
    date = meta.get("date_export")
    try:
        collection = ouvrir_index(dossier, encodeur, date)
    except IndexIncompatible:
        collection = ouvrir_index(dossier, encodeur, date, reconstruire=True)
    extraits = [extrait for offre in offres for extrait in decouper_offre(offre)]
    indexer(extraits, collection, encodeur)
    lisible = datetime.fromisoformat(date).strftime("%d/%m/%Y") if date else "date inconnue"
    return collection, {"nombre": len(offres), "fictif": meta["fictif"], "date": lisible}


def offres_du_moment(dossier: Path = RACINE / "data", client: httpx.Client | None = None) -> Path:
    """Fichier d'offres de la page de questions : celles de la page Altia en ligne, sinon celles du dépôt.

    Les vraies offres ne sont pas dans le dépôt : elles sont lues sur la page publiée. Sans
    LLM_OFFRES_REELLES=oui, on reste sur les offres fictives, que le garde-fou laisse passer.
    """
    if os.environ.get("LLM_OFFRES_REELLES", "").strip().lower() != "oui":
        return OFFRES_SITE
    try:
        reponse = (client or httpx).get(OFFRES_EN_LIGNE, timeout=20)
        reponse.raise_for_status()
        if not reponse.json()["offres"]:
            return OFFRES_SITE
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return OFFRES_SITE  # la page de questions reste utilisable même si l'autre page ne répond pas
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / "offres_en_ligne.json"
    fichier.write_bytes(reponse.content)
    return fichier


class Quota:
    """Nombre maximal de questions sur une fenêtre glissante, partagé par tous les visiteurs.

    Le compteur vit en mémoire : il repart de zéro si l'application redémarre, ce qui suffit pour
    une démo (la limite du fournisseur reste la protection finale).
    """

    def __init__(self, maximum: int = QUESTIONS_PAR_HEURE, fenetre: float = 3600.0, horloge=time.monotonic):
        self.maximum, self.fenetre, self.horloge = maximum, fenetre, horloge
        self.instants: deque[float] = deque()
        self.verrou = threading.Lock()  # Streamlit sert chaque visiteur dans son propre fil d'exécution

    def prendre(self) -> bool:
        """Réserve une question si le quota le permet ; renvoie False sinon."""
        with self.verrou:
            maintenant = self.horloge()
            while self.instants and maintenant - self.instants[0] >= self.fenetre:
                self.instants.popleft()
            if len(self.instants) >= self.maximum:
                return False
            self.instants.append(maintenant)
            return True

    def attente(self) -> float:
        """Secondes avant qu'une question se libère (0 si le quota n'est pas atteint)."""
        with self.verrou:
            if len(self.instants) < self.maximum:
                return 0.0
            return max(0.0, self.fenetre - (self.horloge() - self.instants[0]))
