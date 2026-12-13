"""Récupère toutes les offres d'alternance rediffusables et les enregistre dans data/brut/offres.json.

Exemple : python scripts/recuperer_offres.py
"""

import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

from assistant_rag.collecte import (
    ErreurCollecte,
    collecter,
    creer_client,
    creer_client_stockage,
    enregistrer,
    lire_export,
)

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "data" / "brut" / "offres.json"  # dossier ignoré par Git


def main() -> int:
    load_dotenv(RACINE / ".env")
    cle = os.getenv("LBA_API_KEY", "").strip()
    if not cle:
        print("Clé absente : copie .env.example en .env, puis remplis LBA_API_KEY.", file=sys.stderr)
        return 1

    print("Lecture de l'export complet de l'API (environ 800 Mo, sans l'enregistrer : 5 à 10 minutes)...")
    try:
        with creer_client(cle) as client, creer_client_stockage() as client_stockage:
            date_export, elements = lire_export(client, client_stockage)
            resultat = collecter(elements, date_export)
    except ErreurCollecte as erreur:
        print(erreur, file=sys.stderr)
        return 1
    except httpx.HTTPError as erreur:
        print(f"Le téléchargement de l'export a échoué : {erreur}", file=sys.stderr)
        return 1

    meta = resultat["meta"]
    if not meta["nombre_offres"]:
        print("Aucune offre trouvée : le fichier existant n'est pas modifié.", file=sys.stderr)
        return 1
    enregistrer(resultat, SORTIE)

    print(f"Export du {meta['date_export']}")
    print(f"Offres dans l'export        : {meta['offres_lues']}")
    print(f"Actives et rediffusables    : {meta['offres_valides']}")
    print(f"Enregistrées sans doublons  : {meta['nombre_offres']} dans {SORTIE.relative_to(RACINE)}")
    for domaine, total in meta["par_domaine"].items():
        print(f"  - {domaine} : {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
