"""Prépare les offres affichées par Altia (site/offres.json) à partir d'une collecte.

python scripts/preparer_site.py                                    # vraies offres (data/brut/offres.json)
python scripts/preparer_site.py --source data/exemple/offres.json  # offres fictives

Seules les offres data, IA, embarqué et logiciel sont gardées, avec les champs utiles à la page.
Les données viennent de La bonne alternance : voir docs/autorisation_lba.md.
"""

import argparse
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DOMAINES = ("data", "ia", "embarque", "software")
CHAMPS = (
    "id", "titre", "domaine", "type_contrat", "entreprise", "lieu", "debut", "duree_mois",
    "teletravail", "description", "competences_attendues", "date_expiration", "url", "source",
    # Utiles à la page de questions, qui lit le même fichier
    "types_contrat", "secteur", "diplome", "competences_a_acquerir", "conditions_acces",
    "presentation_entreprise", "date_publication", "publiee_par_une_ecole",
)


def preparer(donnees: dict) -> dict:
    """Garde les alternances des domaines suivis, et refuse un fichier sans aucune offre."""
    offres = [
        {champ: offre.get(champ) for champ in CHAMPS}
        for offre in donnees["offres"]
        if offre["domaine"] in DOMAINES and offre["type_contrat"] == "alternance"
    ]
    if not offres:
        raise ValueError("Aucune offre à publier : la collecte est vide ou son format a changé.")
    fictif = all(offre["source"] == "Offre fictive" for offre in offres)
    return {"meta": {"date_export": donnees["meta"].get("date_export"), "fictif": fictif}, "offres": offres}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, default=RACINE / "data" / "brut" / "offres.json")
    parser.add_argument("--sortie", type=Path, default=RACINE / "site" / "offres.json")
    parser.add_argument("--minimum", type=int, default=1, help="refuse de publier s'il y a moins d'offres que cela")
    args = parser.parse_args()
    site = preparer(json.loads(args.source.read_text(encoding="utf-8")))
    if len(site["offres"]) < args.minimum:
        raise SystemExit(f"{len(site['offres'])} offres seulement (minimum {args.minimum}) : rien n'est écrit.")
    args.sortie.write_text(json.dumps(site, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(site['offres'])} offres écrites dans {args.sortie}")


if __name__ == "__main__":
    main()
