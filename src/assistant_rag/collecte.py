"""Collecte d'offres d'alternance avec l'API La bonne alternance.

Le parcours d'une offre : export complet de l'API, lu en flux → tri (expirées, pourvues, non
rediffusables) → conversion → domaine (titre, puis description et code ROME) dans un format simple, avec masquage des
coordonnées → suppression des doublons → fichier JSON.

Pourquoi l'export et pas la recherche ? La recherche renvoie peu d'offres par code métier, et les métiers
du numérique sont éclatés sur des dizaines de codes ROME. L'export contient toutes les offres en une fois.

Documentation de l'API : https://api.apprentissage.beta.gouv.fr/fr/documentation-technique
"""

import html
import json
import re
import time
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime, timezone
from pathlib import Path

import httpx
import ijson

URL_API = "https://api.apprentissage.beta.gouv.fr/api"
DOMAINES = ("data", "ia", "embarque", "software")
AUTRE = "autre"  # tous les autres métiers : commerce, santé, BTP...

# Les codes ROME sont trop larges (H1206 mélange chimie et électronique) : le titre est plus fiable.
# L'ordre compte : « IA embarquée » est classé en embarqué, « développeur data » en data.
MOTS_CLES_TITRE = {
    "embarque": re.compile(r"\bembarqu|\bembedded\b|\bfirmware\b|\bmicrocontr|\bfpga\b|\bvlsi\b|\bros ?2\b|\brtos\b", re.I),
    "ia": re.compile(
        r"\bIA\b|\bAI\b|intelligence artificielle|machine learning|deep learning|\bLLM\b|\bNLP\b"
        r"|computer vision|vision par ordinateur|\bdeep\b|r[ée]seaux? de neurones",
        re.I,
    ),
    "data": re.compile(r"\bdata\b|\bdonnées\b|business intelligence|\bBI\b", re.I),
    "software": re.compile(
        r"d[ée]velopp(?:eur|euse)|d[ée]veloppement (?:logiciel|web|d'applications)|\bdeveloper\b|\bsoftware\b"
        r"|ing[ée]nieure? (?:logiciel|d[ée]veloppement)|full.?stack|front.?end|back.?end|\bdevops\b"
        r"|int[ée]grateur (?:web|front)|informaticien|d[ée]veloppement (?:d'|des |de )?outils"
        r"|middleware|g[ée]nie logiciel|\bBUT informatique\b",
        re.I,
    ),
}
# Titres écartés même s'ils contiennent un mot-clé : « développeur commercial », « business developer IA »...
# L'API classe toutes les offres en apprentissage ou en contrat de professionnalisation, même celles
# qui proposent un stage : seul le titre le dit. Une offre « stage ou alternance » reste une alternance.
TYPES_CONTRAT = ("alternance", "stage")
STAGE = re.compile(r"\bstag(e|es|iaire|iaires)\b", re.I)
ALTERNANCE = re.compile(r"altern|apprenti|apprentissage|contrat pro|professionnalisation", re.I)

HORS_SUJET = re.compile(
    r"commercia|business d[ée]velop|\bvente\b|vendeu|prospection|marketing|\bRH\b|ressources humaines|\bSAV\b"
    # Postes de gestion où « data » ou « IA » n'est qu'un mot du titre (« Assistant de gestion - CAR DATA »)
    r"|\baffaires\b|business manager|office manager|assistant(?:e|\(e\))? (?:de gestion|comptable|de direction|administratif)"
    r"|comptab|\bpaie\b|social media|communication",
    re.I,
)

PAUSE_ENTRE_APPELS = 1.0  # en secondes
ESSAIS_MAX = 4

TELETRAVAIL = {"onsite": "sur site", "remote": "à distance", "hybrid": "hybride"}

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
TELEPHONE = re.compile(r"(?<!\d)(?:(?:\+|00)33[\s.-]?(?:\(0\)[\s.-]?)?|0)[1-9](?:[\s.-]?\d{2}){4}(?!\d)")
BALISE_FIN_DE_LIGNE = re.compile(r"<br\s*/?>|</(?:p|li|div|h[1-6])>", re.I)
BALISE = re.compile(r"</?[a-zA-Z][^>]*>")


class ErreurCollecte(Exception):
    """Erreur compréhensible par la personne qui lance le script."""


# --- Nettoyage et conversion ------------------------------------------------


def nettoyer_texte(texte: str | None) -> str:
    """Retire le HTML et masque les e-mails et téléphones (données personnelles inutiles ici)."""
    if not texte:
        return ""
    texte = html.unescape(texte)
    texte = BALISE.sub("", BALISE_FIN_DE_LIGNE.sub("\n", texte))
    texte = EMAIL.sub("[e-mail masqué]", texte)
    texte = TELEPHONE.sub("[téléphone masqué]", texte)
    lignes = (re.sub(r"\s+", " ", ligne).strip() for ligne in texte.splitlines())
    return "\n".join(ligne for ligne in lignes if ligne)


def classer(titre: str) -> str | None:
    """Donne le domaine d'une offre d'après son titre, ou None si elle est hors sujet."""
    if HORS_SUJET.search(titre):
        return None
    for domaine, motif in MOTS_CLES_TITRE.items():
        if motif.search(titre):
            return domaine
    return None


def _sans_accents(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in texte if not unicodedata.combining(c))


# Quand le titre ne suffit pas (« Alternant(e) informatique », « Apprenti(e) BUT »...), on lit la description
# et les compétences. Chaque domaine a son lexique ; un score compte les termes différents trouvés.
# Les textes sont comparés sans accents ni majuscules.
LEXIQUES = {
    "embarque": [
        r"microcontr", r"firmware", r"\b(free)?rtos\b", r"\bstm32\b", r"\bcortex\b", r"\byocto\b",
        r"linux embarque", r"systemes? embarques?", r"logiciels? embarques?", r"\bfpga\b", r"\bvhdl\b",
        r"bus can\b", r"\bautosar\b", r"temps reel", r"electronique embarquee", r"\bbare.?metal\b",
    ],
    "ia": [
        r"machine learning", r"apprentissage automatique", r"deep learning", r"reseaux? de neurones",
        r"\bllms?\b", r"ia generative", r"\bgenai\b", r"\bnlp\b", r"traitement (automatique )?du langage",
        r"vision par ordinateur", r"computer vision", r"\bpytorch\b", r"\btensorflow\b", r"scikit.?learn",
        r"\brag\b", r"intelligence artificielle", r"agents? (ia|intelligents?)", r"\bchatgpt\b", r"\bopenai\b",
        r"\bhugging ?face\b", r"\bmlops\b", r"modeles? predictifs?",
    ],
    "data": [
        r"\bsql\b", r"power ?bi", r"\blooker\b", r"\bqlik\b", r"\btableau software\b", r"data ?vi[sz]",
        r"\betl\b", r"\btalend\b", r"data ?warehouse", r"entrepot de donnees", r"big data", r"\bspark\b",
        r"\bairflow\b", r"\bdbt\b", r"\bsnowflake\b", r"\bbigquery\b", r"\bpandas\b", r"statistiques?\b",
        r"analyse (de|des) donnees", r"data analyst", r"data engineer", r"data scien", r"business intelligence",
        r"qualite des donnees", r"gouvernance des donnees", r"modelisation (de|des) donnees", r"\bdatabricks\b",
    ],
    "software": [
        r"\bjava\b", r"javascript", r"typescript", r"\breact", r"\bangular\b", r"\bvue\.?js\b", r"\bnode\.?js\b",
        r"\bphp\b", r"\bsymfony\b", r"\blaravel\b", r"\bc#", r"\.net\b", r"\bdjango\b", r"\bflask\b", r"\bfastapi\b",
        r"\bspring\b", r"api rest", r"\bgit\b", r"developpement (web|logiciel|d.applications|informatique)",
        r"\bhtml\b", r"\bcss\b", r"\bkotlin\b", r"\bswift\b", r"\bflutter\b", r"\bdocker\b", r"\bkubernetes\b",
        r"ci/cd", r"tests? unitaires", r"\bc\+\+", r"\bpython\b",
    ],
}
LEXIQUES_COMPILES = {d: [re.compile(m) for m in motifs] for d, motifs in LEXIQUES.items()}
# Codes ROME du numérique et de la donnée (famille M18 et deux fiches « études et statistiques »).
# Seuls, ils sont trop larges (M1886 mélange e-commerce et IA, M1824 désigne des commerciaux) : ils
# servent seulement à autoriser la lecture de la description, comme un titre technique mais vague.
ROME_NUMERIQUE = re.compile(r"^M18|^M1405$|^M1419$")
TITRE_TECHNIQUE = re.compile(
    r"informati|ing[ée]nieu|technicien|d[ée]veloppement|digital|num[ée]rique|\bIT\b|\bSI\b|syst[eè]mes?|logiciel"
    r"|consultant",
    re.I,
)
SEUIL_DESCRIPTION = 3  # termes différents d'un même lexique à trouver dans la description


def scores_description(texte: str) -> dict[str, int]:
    """Nombre de termes différents de chaque lexique trouvés dans le texte."""
    texte = _sans_accents(texte)
    return {d: sum(1 for m in motifs if m.search(texte)) for d, motifs in LEXIQUES_COMPILES.items()}


def classer_offre(offre: dict) -> str:
    """Domaine d'une offre convertie : d'abord le titre, puis la description et le code ROME.

    1. Titre hors sujet (commercial, marketing, RH, gestion...) : « autre », même s'il parle d'IA ou de data.
    2. Titre explicite (« Data Analyst », « Développeur Java ») : la règle du titre décide.
    3. Titre technique mais vague (« Alternant(e) informatique ») ou code ROME du numérique : le domaine
       dont le lexique a le meilleur score dans la description et les compétences, s'il atteint le seuil.
       Un titre sans rapport (« Chef de projets santé ») n'est jamais classé par sa seule description.
    En cas d'égalité, l'ordre des lexiques tranche : embarqué, IA, data, software (du plus spécifique au plus large).
    """
    titre = offre.get("titre") or ""
    if HORS_SUJET.search(titre):
        return AUTRE
    if domaine := classer(titre):
        return domaine
    numerique = any(ROME_NUMERIQUE.search(code) for code in offre.get("codes_rome") or [])
    if not (numerique or TITRE_TECHNIQUE.search(titre)):
        return AUTRE
    texte = " ".join([offre.get("description") or "", *(offre.get("competences_attendues") or [])])
    scores = scores_description(texte)
    meilleur = max(scores, key=lambda d: scores[d])  # max garde le premier en cas d'égalité
    return meilleur if scores[meilleur] >= SEUIL_DESCRIPTION else AUTRE


def classer_contrat(titre: str) -> str:
    """Donne « stage » si le titre annonce un stage sans parler d'alternance, sinon « alternance »."""
    return "stage" if STAGE.search(titre) and not ALTERNANCE.search(titre) else "alternance"


def convertir(brute: dict, domaine: str) -> dict:
    """Convertit une offre de l'API dans un format plat, qui ne garde que les champs utiles."""
    identifiant, lieu_travail = brute["identifier"], brute["workplace"]
    contrat, offre = brute["contract"], brute["offer"]
    source = identifiant["partner_label"]
    titre = nettoyer_texte(offre["title"])
    naf = lieu_travail["domain"].get("naf") or {}
    return {
        # Les offres France Travail n'ont pas d'identifiant La bonne alternance : on en construit un.
        "id": identifiant["id"] or f"{_normaliser(source).replace(' ', '-')}-{identifiant['partner_job_id']}",
        "titre": titre,
        "domaine": domaine,
        "type_contrat": classer_contrat(titre),
        "entreprise": lieu_travail["name"],
        "secteur": naf.get("label"),
        "presentation_entreprise": nettoyer_texte(lieu_travail["description"]),
        "lieu": lieu_travail["location"]["address"],
        "types_contrat": contrat["type"],
        "debut": contrat["start"],
        "duree_mois": contrat["duration"],
        "teletravail": TELETRAVAIL.get(contrat["remote"]),
        "diplome": (offre["target_diploma"] or {}).get("label"),
        "description": nettoyer_texte(offre["description"]),
        "competences_attendues": [nettoyer_texte(c) for c in offre["desired_skills"]],
        "competences_a_acquerir": [nettoyer_texte(c) for c in offre["to_be_acquired_skills"]],
        "conditions_acces": [nettoyer_texte(c) for c in offre["access_conditions"]],
        "codes_rome": offre["rome_codes"],
        "date_publication": offre["publication"]["creation"],
        "date_expiration": offre["publication"]["expiration"],
        "url": brute["apply"]["url"],
        "source": source,
        # Vrai si l'annonce est publiée par une école : l'entreprise affichée est alors l'école.
        "publiee_par_une_ecole": brute["is_delegated"],
    }


# --- Tri, doublons et sélection ---------------------------------------------


def est_valide(brute: dict, maintenant: datetime) -> bool:
    """Une offre est gardée si elle est active, pas expirée, et si sa source autorise la rediffusion."""
    expiration = brute["offer"]["publication"]["expiration"]
    return brute["offer"]["status"] == "Active" and brute["offer"].get("multicast") is True and (
        expiration is None or datetime.fromisoformat(expiration) > maintenant
    )


def _normaliser(texte: str | None) -> str:
    """« Data Analyst (H/F) » et « DATA ANALYST H/F » donnent le même texte."""
    sans_accent = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", sans_accent.lower()))


def _empreinte(offre: dict) -> tuple[str, str, str]:
    """Deux offres de même titre, même employeur et même code postal sont considérées identiques."""
    code_postal = re.search(r"\b\d{5}\b", offre["lieu"])
    return (
        _normaliser(offre["titre"]),
        # Employeur anonyme : on compare la description pour ne pas confondre deux entreprises.
        _normaliser(offre["entreprise"]) or _normaliser(offre["description"]),
        code_postal.group() if code_postal else _normaliser(offre["lieu"]),
    )


def sans_doublons(offres: list[dict]) -> list[dict]:
    """Retire les offres vues deux fois : même identifiant, ou même annonce publiée plusieurs fois."""
    ids, empreintes, uniques = set(), set(), []
    for offre in offres:
        empreinte = _empreinte(offre)
        if offre["id"] in ids or empreinte in empreintes:
            continue
        ids.add(offre["id"])
        empreintes.add(empreinte)
        uniques.append(offre)
    return uniques


# --- Appels à l'API ---------------------------------------------------------


def creer_client(cle: str) -> httpx.Client:
    """Prépare un client HTTP authentifié pour l'API."""
    return httpx.Client(base_url=URL_API, headers={"Authorization": f"Bearer {cle}"}, timeout=60)


def creer_client_stockage() -> httpx.Client:
    """Client sans clé pour télécharger l'export : la clé ne doit pas partir vers le site de stockage."""
    return httpx.Client(timeout=httpx.Timeout(60, read=300))


def _adresse_export(client: httpx.Client, pause: Callable[[float], None]) -> dict:
    """Demande l'adresse du fichier d'export, et réessaie si l'API est saturée ou en panne."""
    probleme = ""
    for essai in range(ESSAIS_MAX):
        pause(PAUSE_ENTRE_APPELS)
        try:
            reponse = client.get("/job/v1/export")
        except httpx.TransportError as erreur:
            probleme = f"connexion impossible ({type(erreur).__name__})"
            pause(2**essai)
            continue
        if reponse.status_code == 200:
            try:
                return reponse.json()
            except ValueError:
                # Pendant une maintenance, l'API répond 200 avec une page web à la place des données.
                raise ErreurCollecte(
                    "L'API La bonne alternance n'a pas renvoyé de données : elle est sans doute en maintenance. "
                    "Regarde https://api.apprentissage.beta.gouv.fr/fr, puis relance plus tard. "
                    "Le fichier existant n'est pas modifié."
                ) from None
        if reponse.status_code in (401, 403):
            raise ErreurCollecte("Clé API refusée : vérifie LBA_API_KEY dans le fichier .env (clé expirée ?).")
        if reponse.status_code != 429 and reponse.status_code < 500:
            raise ErreurCollecte(f"L'API a refusé la demande (code {reponse.status_code}) : {reponse.text[:300]}")
        probleme = f"code {reponse.status_code}"
        # L'API indique combien de temps attendre (2 exports par minute) ; sinon l'attente double.
        attente = reponse.headers.get("retry-after", "")
        pause(int(attente) if attente.isdigit() else 2**essai)
    raise ErreurCollecte(f"L'API ne répond pas après {ESSAIS_MAX} essais : {probleme}.")


class _Flux:
    """Présente les morceaux reçus par le réseau comme un fichier, pour que ijson les lise au fil de l'eau."""

    def __init__(self, morceaux: Iterator[bytes]):
        self.morceaux, self.reste = morceaux, b""

    def read(self, taille: int = 65536) -> bytes:
        while len(self.reste) < taille:
            morceau = next(self.morceaux, None)
            if morceau is None:
                break
            self.reste += morceau
        lu, self.reste = self.reste[:taille], self.reste[taille:]
        return lu


def lire_export(
    client: httpx.Client, client_stockage: httpx.Client, pause: Callable[[float], None] = time.sleep
) -> tuple[str | None, Iterator[dict]]:
    """Renvoie la date de l'export et ses éléments, lus un par un.

    Le fichier pèse environ 800 Mo : il n'est jamais enregistré ni chargé en entier en mémoire.
    """
    export = _adresse_export(client, pause)

    def elements() -> Iterator[dict]:
        # L'adresse reçue n'est valable que 2 minutes : le téléchargement doit commencer tout de suite.
        with client_stockage.stream("GET", export["url"]) as reponse:
            reponse.raise_for_status()
            yield from ijson.items(_Flux(reponse.iter_bytes()), "item", use_float=True)

    return export.get("lastUpdate"), elements()


def collecter(elements: Iterable[dict], date_export: str | None, maintenant: datetime | None = None) -> dict:
    """Garde toutes les offres utilisables de l'export, chacune avec son domaine, et résume le tri."""
    maintenant = maintenant or datetime.now(timezone.utc)
    lues, offres = 0, []
    for element in elements:
        # Les « recruteurs » sont des entreprises sans offre déposée : on ne les garde pas.
        if element["identifier"]["partner_label"] == "recruteurs_lba" or not element.get("offer"):
            continue
        lues += 1
        if est_valide(element, maintenant):
            offre = convertir(element, AUTRE)
            offre["domaine"] = classer_offre(offre)  # titre, puis description et code ROME
            offres.append(offre)
    # Les plus récentes d'abord ; sans doublons, c'est la première version vue qui est gardée.
    offres.sort(key=lambda o: o["date_publication"] or "", reverse=True)
    uniques = sans_doublons(offres)
    return {
        "meta": {
            "source": "API La bonne alternance, route d'export",
            "date_export": date_export,
            "date_collecte": maintenant.isoformat(timespec="seconds"),
            "offres_lues": lues,
            "offres_valides": len(offres),
            "nombre_offres": len(uniques),
            "par_domaine": {d: n for d in (*DOMAINES, AUTRE) if (n := sum(o["domaine"] == d for o in uniques))},
        },
        "offres": uniques,
    }


def enregistrer(resultat: dict, fichier: Path) -> None:
    """Écrit le JSON en passant par un fichier temporaire, pour ne jamais laisser un fichier incomplet."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    temporaire = fichier.with_suffix(".tmp")
    temporaire.write_text(json.dumps(resultat, ensure_ascii=False, indent=2), encoding="utf-8")
    temporaire.replace(fichier)
