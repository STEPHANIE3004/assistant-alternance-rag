"""Appel d'un LLM par API, au format « chat completions » d'OpenAI.

Ce format est proposé par la plupart des fournisseurs (Groq, Mistral, OpenAI) et par Ollama, qui fait
tourner un modèle sur son propre ordinateur. Changer de fournisseur revient donc à changer une adresse,
un nom de modèle et une clé dans le fichier .env, sans toucher au code.
"""

import os
import time
from urllib.parse import urlparse
from collections.abc import Callable, Mapping
from typing import Protocol

import httpx

# Adresses connues ; LLM_URL permet d'en utiliser une autre.
FOURNISSEURS = {
    "groq": "https://api.groq.com/openai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "openai": "https://api.openai.com/v1",
    "ollama": "http://localhost:11434/v1",  # local : aucune clé, rien ne quitte l'ordinateur
}
# Modèle utilisé si LLM_MODELE est vide (modèle « de production » dans la documentation de Groq).
MODELES_PAR_DEFAUT = {"groq": "openai/gpt-oss-120b"}
ESSAIS_MAX = 4


class ErreurLLM(Exception):
    """Le LLM n'a pas pu répondre : configuration incomplète, clé refusée, service indisponible."""


class LLM(Protocol):
    """Ce dont le reste du programme a besoin : un nom et une fonction qui répond à des messages."""

    nom: str
    local: bool  # vrai si le modèle tourne sur cet ordinateur : rien n'est envoyé à un tiers

    def completer(self, messages: list[dict]) -> str: ...


class ClientChat:
    """Client pour toute API compatible avec le format OpenAI."""

    def __init__(
        self,
        url: str,
        modele: str,
        cle: str | None = None,
        transport: httpx.BaseTransport | None = None,  # remplacé par un faux serveur dans les tests
        pause: Callable[[float], None] = time.sleep,
    ):
        self.nom = modele
        self.local = urlparse(url).hostname in ("localhost", "127.0.0.1", "::1")
        self.modele = modele
        self.pause = pause
        entetes = {"Authorization": f"Bearer {cle}"} if cle else {}
        self.client = httpx.Client(base_url=url.rstrip("/"), headers=entetes, timeout=120, transport=transport)

    def completer(self, messages: list[dict]) -> str:
        """Envoie la conversation et renvoie le texte de la réponse."""
        # Température 0 : la réponse la plus probable, pour des résultats stables et comparables.
        corps = {"model": self.modele, "messages": messages, "temperature": 0}
        probleme = ""
        for essai in range(ESSAIS_MAX):
            try:
                reponse = self.client.post("/chat/completions", json=corps)
            except httpx.TransportError as erreur:
                probleme = f"connexion impossible ({type(erreur).__name__})"
                self.pause(2**essai)
                continue
            if reponse.status_code == 200:
                return reponse.json()["choices"][0]["message"]["content"] or ""
            if reponse.status_code in (401, 403):
                raise ErreurLLM("Clé refusée par le fournisseur du LLM : vérifie LLM_API_KEY dans le fichier .env.")
            if reponse.status_code == 429 or reponse.status_code >= 500:
                # Quota dépassé ou service saturé : on attend ce que le serveur demande, puis on réessaie.
                probleme = f"code {reponse.status_code}"
                attente = reponse.headers.get("retry-after", "")
                self.pause(float(attente) if attente.replace(".", "", 1).isdigit() else 2**essai)
                continue
            raise ErreurLLM(f"Le LLM a refusé la demande (code {reponse.status_code}) : {reponse.text[:300]}")
        raise ErreurLLM(f"Le LLM ne répond pas après {ESSAIS_MAX} essais : {probleme}.")


def depuis_env(env: Mapping[str, str] = os.environ) -> ClientChat:
    """Construit le client à partir des variables LLM_* (lues dans le fichier .env)."""
    fournisseur = env.get("LLM_FOURNISSEUR", "groq").strip().lower()
    url = env.get("LLM_URL", "").strip() or FOURNISSEURS.get(fournisseur)
    if not url:
        raise ErreurLLM(f"Fournisseur inconnu : {fournisseur}. Choisis parmi {', '.join(FOURNISSEURS)} ou donne LLM_URL.")
    modele = env.get("LLM_MODELE", "").strip() or MODELES_PAR_DEFAUT.get(fournisseur, "")
    if not modele:
        raise ErreurLLM("LLM_MODELE est vide dans le fichier .env : indique le modèle à utiliser.")
    cle = env.get("LLM_API_KEY", "").strip() or None
    if cle is None and fournisseur != "ollama":
        raise ErreurLLM("LLM_API_KEY est vide dans le fichier .env : ajoute la clé du fournisseur.")
    return ClientChat(url, modele, cle)
