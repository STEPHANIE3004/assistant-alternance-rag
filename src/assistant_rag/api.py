"""API web de l'assistant : GET /health et POST /ask.

Lancement : python scripts/lancer_api.py (voir le README), puis documentation sur http://localhost:8000/docs.
Configuration par variables d'environnement ou fichier .env :
    INDEX_CHEMIN         dossier de l'index ChromaDB (data/chroma par défaut)
    LLM_*                fournisseur du LLM (voir .env.example)
    LLM_OFFRES_REELLES   « oui » seulement après l'accord de La bonne alternance
"""

import os
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import chromadb
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from assistant_rag.indexation import NOM_COLLECTION, Encodeur, EncodeurE5
from assistant_rag.llm import LLM, ErreurLLM, depuis_env
from assistant_rag.reponse import EnvoiRefuse, repondre

RACINE = Path(__file__).resolve().parents[2]


@dataclass
class Services:
    """Ce que l'API charge une seule fois au démarrage, puis réutilise à chaque question."""

    collection: chromadb.Collection
    encodeur: Encodeur
    llm: LLM | None  # None si le LLM n'est pas configuré : /health le signale, /ask répond 503
    erreur_llm: str | None = None
    offres_reelles_autorisees: bool = False


def charger_depuis_env() -> Services:
    """Charge l'index, le modèle d'embeddings et le client LLM d'après la configuration."""
    load_dotenv(RACINE / ".env")
    chemin = Path(os.environ.get("INDEX_CHEMIN", RACINE / "data" / "chroma"))
    if not chemin.exists():
        raise RuntimeError(f"Index introuvable : {chemin}. Lance d'abord scripts/indexer.py.")
    collection = chromadb.PersistentClient(path=str(chemin)).get_collection(NOM_COLLECTION, embedding_function=None)
    try:
        llm, erreur = depuis_env(), None
    except ErreurLLM as probleme:
        llm, erreur = None, str(probleme)
    autorise = os.environ.get("LLM_OFFRES_REELLES", "").strip().lower() == "oui"
    return Services(collection, EncodeurE5(), llm, erreur, autorise)


# --- Format des échanges (vérifié automatiquement par FastAPI, et décrit dans /docs) ---------------


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500, examples=["Quelles alternances en data à Paris ?"])
    domaine: Literal["data", "ia", "embarque", "software", "autre"] | None = None
    contrat: Literal["alternance", "stage"] | None = None
    k: int = Field(default=5, ge=1, le=10, description="nombre d'offres données au LLM")


class Source(BaseModel):
    numero: int
    offre_id: str
    titre: str
    entreprise: str
    lieu: str
    domaine: str
    type_contrat: str
    url: str
    score: float


class Reponse(BaseModel):
    question: str
    reponse: str
    refus: bool
    non_appuyee: bool = Field(description="ni refus ni citation d'une offre existante")
    sources_citees: list[Source]
    sources_lues: list[Source]
    citations_inventees: list[int]
    modele: str | None


class Sante(BaseModel):
    statut: Literal["ok"]
    extraits_indexes: int
    llm: str | None
    llm_local: bool | None
    probleme_llm: str | None


# --- Application ----------------------------------------------------------------------------------


def creer_app(charger: Callable[[], Services] = charger_depuis_env) -> FastAPI:
    """Construit l'application. Les tests passent leur propre fonction de chargement (faux modèles)."""

    @asynccontextmanager
    async def cycle_de_vie(app: FastAPI):
        app.state.services = charger()  # une fois au démarrage : le modèle met plusieurs secondes à charger
        yield

    app = FastAPI(
        title="Assistant alternance RAG",
        description="Répond aux questions sur les offres d'alternance en citant ses sources.",
        version="0.4.0",
        lifespan=cycle_de_vie,
    )

    @app.get("/health", response_model=Sante)
    def health() -> Sante:
        services: Services = app.state.services
        return Sante(
            statut="ok",
            extraits_indexes=services.collection.count(),
            llm=services.llm.nom if services.llm else None,
            llm_local=getattr(services.llm, "local", None) if services.llm else None,
            probleme_llm=services.erreur_llm,
        )

    # « def » et non « async def » : le calcul est bloquant, FastAPI le lance alors dans un fil à part.
    @app.post("/ask", response_model=Reponse)
    def ask(demande: Question) -> dict:
        services: Services = app.state.services
        if services.llm is None:
            raise HTTPException(503, f"LLM non configuré : {services.erreur_llm}")
        try:
            return repondre(
                demande.question, services.collection, services.encodeur, services.llm,
                demande.k, demande.domaine, demande.contrat, services.offres_reelles_autorisees,
            )
        except EnvoiRefuse as refus:
            raise HTTPException(403, str(refus)) from refus  # garde-fou CGU : refus volontaire
        except ErreurLLM as panne:
            raise HTTPException(502, str(panne)) from panne  # le fournisseur du LLM n'a pas répondu

    return app


app = creer_app()
