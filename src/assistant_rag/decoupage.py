"""Découpage des offres en extraits, l'unité que le moteur de recherche compare à la question.

Pourquoi découper ? Le modèle d'embeddings ne lit que 512 jetons (environ 1 500 caractères), et un
vecteur résume mieux un passage court et précis qu'une offre entière.

Chaque extrait reste compréhensible seul :
- le premier contient la fiche de l'offre (titre, entreprise, lieu, contrat, diplôme) ;
- les suivants rappellent en tête le titre, l'entreprise et le lieu.
"""

from datetime import datetime

VERSION_DECOUPAGE = 1  # à augmenter si les règles changent : l'index devra alors être reconstruit
TAILLE_CORPS = 800  # caractères de texte par extrait, sans compter la fiche ou le rappel
CHEVAUCHEMENT = 150  # caractères repris d'un extrait au suivant, pour ne pas couper une idée en deux
TAILLE_MAX_EXTRAIT = 1400  # fiche comprise ; reste sous la limite de lecture du modèle

SEPARATEURS = ("\n", ". ", " ")  # du plus naturel au moins naturel


def decouper_texte(texte: str, taille: int = TAILLE_CORPS, chevauchement: int = CHEVAUCHEMENT) -> list[str]:
    """Coupe un texte en morceaux d'au plus `taille` caractères, si possible en fin de paragraphe ou de phrase."""
    texte = texte.strip()
    morceaux, debut = [], 0
    while debut < len(texte):
        fin = min(debut + taille, len(texte))
        if fin < len(texte):
            # On cherche une coupure naturelle dans la seconde moitié du morceau.
            for separateur in SEPARATEURS:
                position = texte.rfind(separateur, debut + taille // 2, fin)
                if position != -1:
                    fin = position + (1 if separateur == ". " else 0)  # garde le point dans le morceau
                    break
        morceau = texte[debut:fin].strip()
        if morceau:
            morceaux.append(morceau)
        if fin >= len(texte):
            break
        # Le morceau suivant reprend un peu avant la coupure, en commençant sur un début de mot.
        reprise = max(fin - chevauchement, debut + 1)
        espace = texte.find(" ", reprise, fin)
        debut = espace + 1 if chevauchement and espace != -1 else fin
    return morceaux


def _date(valeur: str | None) -> str | None:
    """« 2027-09-06T00:00:00.000Z » devient « 06/09/2027 »."""
    return datetime.fromisoformat(valeur).strftime("%d/%m/%Y") if valeur else None


def _lignes(*paires: tuple[str, object]) -> str:
    """Assemble les lignes « Libellé : valeur » en sautant les valeurs absentes."""
    return "\n".join(f"{libelle} : {valeur}" for libelle, valeur in paires if valeur not in (None, "", []))


def fiche(offre: dict) -> str:
    """Les informations clés de l'offre, en tête du premier extrait."""
    return _lignes(
        ("Offre", offre["titre"]),
        ("Entreprise", offre["entreprise"]),
        ("Secteur", offre["secteur"]),
        ("Lieu", offre["lieu"]),
        ("Contrat", " ou ".join(offre["types_contrat"])),
        ("Durée", f"{offre['duree_mois']} mois" if offre["duree_mois"] else None),
        ("Début", _date(offre["debut"])),
        ("Télétravail", offre["teletravail"]),
        ("Diplôme visé", offre["diplome"]),
        ("Publiée par", "une école, pour le compte d'une entreprise" if offre["publiee_par_une_ecole"] else None),
        ("Publiée le", _date(offre["date_publication"])),
    )


def corps(offre: dict) -> str:
    """Le texte libre de l'offre, qui sera découpé."""
    return "\n".join(
        partie
        for partie in (
            offre["description"],
            _lignes(
                ("Compétences attendues", ", ".join(offre["competences_attendues"])),
                ("Compétences à acquérir", ", ".join(offre["competences_a_acquerir"])),
                ("Conditions d'accès", " ".join(offre["conditions_acces"])),
                ("Présentation de l'entreprise", offre["presentation_entreprise"]),
            ),
        )
        if partie
    )


def decouper_offre(offre: dict) -> list[dict]:
    """Découpe une offre en extraits prêts à indexer, avec leurs métadonnées."""
    rappel = "Offre : " + " — ".join(v for v in (offre["titre"], offre["entreprise"], offre["lieu"]) if v)
    morceaux = decouper_texte(corps(offre)) or [""]
    textes = [f"{fiche(offre)}\n{morceaux[0]}".strip()] + [f"{rappel}\n{m}" for m in morceaux[1:]]
    return [
        {
            "id": f"{offre['id']}#{numero}",
            "texte": texte[:TAILLE_MAX_EXTRAIT],
            # ChromaDB n'accepte pas les valeurs vides : None devient une chaîne vide.
            "metadonnees": {
                "offre_id": offre["id"],
                "numero": numero,
                "domaine": offre["domaine"],
                "type_contrat": offre["type_contrat"],
                "titre": offre["titre"],
                "entreprise": offre["entreprise"] or "",
                "lieu": offre["lieu"] or "",
                "url": offre["url"],
                "date_publication": offre["date_publication"] or "",
            },
        }
        for numero, texte in enumerate(textes)
    ]
