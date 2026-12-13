"""Mode démo de l'interface : tout tourne dans le même programme, sans API, sur les offres fictives.

Il sert à la démo en ligne (Streamlit Community Cloud), où seule l'interface peut tourner. L'index
des 19 offres fictives est construit au démarrage ; aucune vraie offre n'est présente, et le garde-fou
de reponse.py refuserait de toute façon de les envoyer au LLM.

La clé du LLM est celle du propriétaire de la démo : un quota limite le nombre de questions, pour
qu'un visiteur ne puisse pas épuiser les limites gratuites du fournisseur.
"""

import json
import threading
import time
from collections import deque
from pathlib import Path

import chromadb

from assistant_rag.decoupage import decouper_offre
from assistant_rag.indexation import Encodeur, indexer, ouvrir_index

RACINE = Path(__file__).resolve().parents[2]
OFFRES_FICTIVES = RACINE / "data" / "exemple" / "offres.json"
INDEX_FICTIF = RACINE / "data" / "chroma_exemple"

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
