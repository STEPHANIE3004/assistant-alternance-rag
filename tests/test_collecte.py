"""Tests de la collecte. Aucun appel réseau : l'API est simulée avec httpx.MockTransport."""

import json
from datetime import datetime, timezone

import httpx
import pytest

from assistant_rag import collecte

MAINTENANT = datetime(2026, 12, 13, tzinfo=timezone.utc)


def offre_api(numero=1, **modifs):
    """Fabrique une offre au format de l'API, avec des valeurs modifiables."""
    v = {
        "titre": f"Développeur Python {numero}",
        "entreprise": "Entreprise Test",
        "adresse": "1 rue du Test 75001 Paris",
        "description": "Développer des outils internes.",
        "creation": "2026-12-01T10:00:00.000Z",
        "expiration": "2027-02-01T00:00:00.000Z",
        "source": "offres_emploi_lba",
        "statut": "Active",
        "id": f"id-{numero}",
        "rome": ["M1805"],
    } | modifs
    return {
        "identifier": {"id": v["id"], "partner_job_id": f"p-{numero}", "partner_label": v["source"]},
        "workplace": {
            "name": v["entreprise"],
            "description": None,
            "location": {"address": v["adresse"], "geopoint": {"type": "Point", "coordinates": [2.3, 48.8]}},
            "domain": {"naf": {"code": "6201Z", "label": "Programmation informatique"}},
        },
        "apply": {"url": f"https://example.org/{numero}", "recipient_id": None},
        "contract": {"start": None, "duration": 12, "type": ["Apprentissage"], "remote": "hybrid"},
        "offer": {
            "title": v["titre"],
            "description": v["description"],
            "desired_skills": ["Rigueur"],
            "to_be_acquired_skills": [],
            "access_conditions": [],
            "publication": {"creation": v["creation"], "expiration": v["expiration"]},
            "rome_codes": v["rome"],
            "target_diploma": {"european": "7", "label": "Master, titre ingénieur"},
            "status": v["statut"],
            "multicast": True,
        },
        "is_delegated": False,
    }


# --- Nettoyage -------------------------------------------------------------


@pytest.mark.parametrize(
    "coordonnee",
    ["06 12 34 56 78", "0612345678", "01.23.45.67.89", "+33 6 12 34 56 78", "+33 (0)6 12 34 56 78", "0033612345678"],
)
def test_masque_les_telephones(coordonnee):
    assert collecte.nettoyer_texte(f"Appelez le {coordonnee} vite") == "Appelez le [téléphone masqué] vite"


def test_masque_les_emails():
    assert collecte.nettoyer_texte("CV à prenom.nom+rh@societe-test.fr.") == "CV à [e-mail masqué]."


def test_ne_masque_pas_les_autres_nombres():
    texte = "Salaire de 1 200 à 1 500 €, réf. 2026-00123, 75001 Paris, SIRET 13002526500013"
    assert collecte.nettoyer_texte(texte) == texte


def test_retire_le_html_mais_garde_les_retours_a_la_ligne():
    assert collecte.nettoyer_texte("<p>Missions&nbsp;:</p><ul><li>Coder</li><li>Tester</li></ul>") == (
        "Missions :\nCoder\nTester"
    )


def test_ne_supprime_pas_un_signe_inferieur():
    assert collecte.nettoyer_texte("Latence < 10 ms et débit > 5 Mo/s") == "Latence < 10 ms et débit > 5 Mo/s"


def test_texte_absent():
    assert collecte.nettoyer_texte(None) == ""


# --- Classement et conversion ---------------------------------------------


@pytest.mark.parametrize(
    "titre, attendu",
    [
        ("Développeur logiciel embarqué C++", "embarque"),
        ("Ingénieur IA embarquée", "embarque"),
        ("Stage – Développeur Logiciel Embarqué et IVL", "embarque"),
        ("Alternant Intelligence Artificielle (H/F)", "ia"),
        ("Machine Learning Engineer", "ia"),
        ("Alternance Data Analyst H/F", "data"),
        ("STAGE OU ALTERNANCE : Consultant BI (H/F)", "data"),
        ("Stage en Ingénierie des Données F/H", "data"),
        ("Développeur web WordPress en alternance (H/F)", "software"),
        ("Alternance Full-Stack Software Engineer", "software"),
        ("ALTERNANCE Intégrateur frontend H/F", "software"),
    ],
)
def test_classe_selon_le_titre(titre, attendu):
    assert collecte.classer(titre) == attendu


@pytest.mark.parametrize(
    "titre",
    [
        "Chargé(e) de Développement Commercial (H/F)",
        "Business Developer B2B - IA, automatisation et solutions no-code (H/F)",
        "Stage - Développeur commercial F/H",
        "Alternant Business Développeur H/F",
        "Alternance - Commercial(e) en vente de programme IA - H/F",
        "Alternance Technicien SAV Electroménager Itinérant H/F",
        "Chef de Projet Social Media & Creative Ads",  # « media » contient « ia »
        "Chargé(e) de développement RH en alternance - H/F",
    ],
)
def test_ecarte_les_titres_hors_sujet(titre):
    assert collecte.classer(titre) is None


@pytest.mark.parametrize(
    "titre",
    [
        "Assistant(e) de gestion - CAR DATA SA - 92",  # « data » n'est que le nom de l'entreprise
        "Data Controller - Assistant Comptable H/F",
        "Office Manager / Bras Droit Ops & IA",
        "Alternance Ingénieur d'Affaires - Business Manager",
    ],
)
def test_ecarte_les_postes_de_gestion(titre):
    assert collecte.classer_offre({"titre": titre, "description": "SQL, Power BI, Python, statistiques"}) == "autre"


@pytest.mark.parametrize(
    ("titre", "attendu"),
    [
        ("ALTERNANCE : BUT Informatique parcours développement F/H", "software"),
        ("Apprenti - Développement Outils de Simulation Numérique", "software"),
        ("Ingénieur Open Source Vlsi - Eda - Alternance H/F", "embarque"),
        ("Stage : Reconstruction des erreurs magnétiques par réseaux Deep Lie Map", "ia"),
    ],
)
def test_nouveaux_titres_techniques(titre, attendu):
    assert collecte.classer_offre({"titre": titre}) == attendu


def offre_vague(titre="Alternant(e) informatique (H/F)", description="", rome=("M1805",)):
    return {"titre": titre, "description": description, "competences_attendues": [], "codes_rome": list(rome)}


def test_description_decide_quand_le_titre_est_vague():
    description = "Vous développerez des API en Java avec Spring, des interfaces React et des tests unitaires."
    assert collecte.classer_offre(offre_vague(description=description)) == "software"
    description = "Pipelines avec Airflow et Spark, requêtes SQL, tableaux de bord Power BI."
    assert collecte.classer_offre(offre_vague(description=description)) == "data"


def test_description_insuffisante_ou_titre_sans_rapport():
    # Deux termes seulement : sous le seuil de 3
    assert collecte.classer_offre(offre_vague(description="Utilisation de SQL et Power BI.")) == "autre"
    # Titre sans rapport et code ROME hors numérique : la description seule ne suffit pas
    sante = offre_vague("Chef de projets santé (H/F)", "SQL, Power BI, statistiques, qualité des données", ("H1105",))
    assert collecte.classer_offre(sante) == "autre"


def test_convertit_une_offre():
    offre = collecte.convertir(offre_api(description="Contact : rh@test.fr"), "software")
    assert offre["id"] == "id-1"
    assert offre["entreprise"] == "Entreprise Test"
    assert offre["duree_mois"] == 12
    assert offre["teletravail"] == "hybride"
    assert offre["diplome"] == "Master, titre ingénieur"
    assert offre["url"] == "https://example.org/1"
    assert "rh@test.fr" not in json.dumps(offre)


def test_identifiant_de_secours_pour_france_travail():
    brute = offre_api(id=None, source="France Travail")
    assert collecte.convertir(brute, "software")["id"] == "france-travail-p-1"


def test_masque_aussi_les_coordonnees_dans_les_listes():
    brute = offre_api()
    brute["offer"]["access_conditions"] = ["Écrire à rh@test.fr"]
    assert collecte.convertir(brute, "software")["conditions_acces"] == ["Écrire à [e-mail masqué]"]


# --- Tri et doublons -------------------------------------------------------


def test_ecarte_les_offres_expirees_ou_pourvues():
    assert collecte.est_valide(offre_api(), MAINTENANT)
    assert collecte.est_valide(offre_api(expiration=None), MAINTENANT)
    assert not collecte.est_valide(offre_api(expiration="2026-11-01T00:00:00Z"), MAINTENANT)
    assert not collecte.est_valide(offre_api(statut="Filled"), MAINTENANT)


def test_retire_une_offre_republiee_par_un_autre_site():
    offres = [
        collecte.convertir(offre_api(1, titre="Data Analyst (H/F)"), "data"),
        collecte.convertir(
            offre_api(2, titre="DATA ANALYST H/F", entreprise="ENTREPRISE TEST", adresse="75001 Paris"), "data"
        ),
    ]
    assert [o["id"] for o in collecte.sans_doublons(offres)] == ["id-1"]


def test_garde_la_meme_offre_dans_deux_villes():
    offres = [
        collecte.convertir(offre_api(1, titre="Data Analyst"), "data"),
        collecte.convertir(offre_api(2, titre="Data Analyst", adresse="69001 Lyon"), "data"),
    ]
    assert len(collecte.sans_doublons(offres)) == 2


def test_sans_nom_d_entreprise_compare_la_description():
    a = collecte.convertir(offre_api(1, titre="Data Analyst", entreprise=None, description="Banque"), "data")
    b = collecte.convertir(offre_api(2, titre="Data Analyst", entreprise=None, description="Santé"), "data")
    assert len(collecte.sans_doublons([a, b])) == 2


# --- Export de l'API -------------------------------------------------------

URL_STOCKAGE = "https://stockage.test/export.json"


def clients_simules(elements, statuts_export=(200,)):
    """Simule l'API (qui donne l'adresse de l'export) et le stockage (qui sert le fichier)."""
    vus = {"api": [], "stockage": []}
    statuts = iter(statuts_export)

    def api(requete):
        vus["api"].append(requete)
        statut = next(statuts)
        if statut != 200:
            return httpx.Response(statut, headers={"retry-after": "3"})
        return httpx.Response(200, json={"url": URL_STOCKAGE, "lastUpdate": "2026-12-13T02:01:59.000Z"})

    def stockage(requete):
        vus["stockage"].append(requete)
        return httpx.Response(200, content=json.dumps(elements).encode())

    client_api = httpx.Client(base_url=collecte.URL_API, transport=httpx.MockTransport(api))
    client_stockage = httpx.Client(transport=httpx.MockTransport(stockage))
    return client_api, client_stockage, vus


def test_lit_l_export_en_flux_sans_envoyer_la_cle_au_stockage():
    client_api, client_stockage, vus = clients_simules([offre_api(1), offre_api(2)])
    client_api.headers["Authorization"] = "Bearer secret"
    date, elements = collecte.lire_export(client_api, client_stockage, pause=lambda s: None)
    assert date == "2026-12-13T02:01:59.000Z"
    assert [e["identifier"]["id"] for e in elements] == ["id-1", "id-2"]
    assert vus["api"][0].url.path == "/api/job/v1/export"
    assert "authorization" not in vus["stockage"][0].headers


def test_attend_puis_reessaie_si_la_limite_est_atteinte():
    client_api, client_stockage, vus = clients_simules([], statuts_export=(429, 200))
    pauses = []
    collecte.lire_export(client_api, client_stockage, pause=pauses.append)
    assert len(vus["api"]) == 2
    assert 3 in pauses


def test_cle_refusee_donne_un_message_clair_sans_reessayer():
    client_api, client_stockage, vus = clients_simules([], statuts_export=(401,))
    with pytest.raises(collecte.ErreurCollecte, match="LBA_API_KEY"):
        collecte.lire_export(client_api, client_stockage, pause=lambda s: None)
    assert len(vus["api"]) == 1


def test_abandonne_apres_plusieurs_pannes():
    client_api, client_stockage, _ = clients_simules([], statuts_export=(503,) * collecte.ESSAIS_MAX)
    with pytest.raises(collecte.ErreurCollecte, match="503"):
        collecte.lire_export(client_api, client_stockage, pause=lambda s: None)


def test_collecte_garde_tous_les_metiers_avec_leur_domaine():
    recruteur = offre_api(9, source="recruteurs_lba", titre="Développeur")
    elements = [
        offre_api(1, titre="Data Analyst", creation="2026-12-01T10:00:00Z"),
        offre_api(2, titre="Ingénieur IA", creation="2026-12-05T10:00:00Z"),
        offre_api(3, titre="Développeur embarqué", creation="2026-12-02T10:00:00Z"),
        offre_api(4, titre="Développeur Python", creation="2026-12-03T10:00:00Z"),
        offre_api(5, titre="Chargé de développement commercial", creation="2026-12-04T10:00:00Z"),
        offre_api(6, titre="Data Engineer", expiration="2020-01-01T00:00:00Z"),  # expirée
        offre_api(7, titre="DATA ANALYST", adresse="75001 Paris", id="autre-site"),  # doublon de l'offre 1
        recruteur,  # entreprise sans offre déposée
    ]
    resultat = collecte.collecter(iter(elements), "2026-12-13T02:01:59.000Z", maintenant=MAINTENANT)
    meta = resultat["meta"]
    # Les plus récentes d'abord ; l'offre commerciale est gardée, dans le domaine « autre ».
    assert [(o["id"], o["domaine"]) for o in resultat["offres"]] == [
        ("id-2", "ia"),
        ("id-5", "autre"),
        ("id-4", "software"),
        ("id-3", "embarque"),
        ("id-1", "data"),
    ]
    assert meta["date_export"] == "2026-12-13T02:01:59.000Z"
    assert meta["offres_lues"] == 7
    assert meta["offres_valides"] == 6
    assert meta["nombre_offres"] == 5
    assert meta["par_domaine"] == {"data": 1, "ia": 1, "embarque": 1, "software": 1, "autre": 1}


def test_ecarte_une_offre_non_rediffusable():
    privee = offre_api(1, titre="Data Analyst")
    privee["offer"]["multicast"] = False
    resultat = collecte.collecter(iter([privee]), None, maintenant=MAINTENANT)
    assert resultat["offres"] == []


def test_enregistrement(tmp_path):
    resultat = {"meta": {"nombre_offres": 1}, "offres": [{"id": "a", "titre": "Développeur é"}]}
    fichier = tmp_path / "brut" / "offres.json"
    collecte.enregistrer(resultat, fichier)
    assert json.loads(fichier.read_text(encoding="utf-8")) == resultat


@pytest.mark.parametrize(
    "titre, attendu",
    [
        ("Stage Data Analyst H/F", "stage"),
        ("Stagiaire Recruteur H/F", "stage"),
        ("Stage ou alternance : Web et automatisation", "alternance"),  # l'alternance est acceptée
        ("Stagiaire en Alternance - Assistant commercial", "alternance"),
        ("Alternance Développeur Python", "alternance"),
        ("Apprenti boulanger", "alternance"),
        ("Technicien de stagecraft", "alternance"),  # « stag » dans un autre mot : pas un stage
    ],
)
def test_type_de_contrat_d_apres_le_titre(titre, attendu):
    assert collecte.classer_contrat(titre) == attendu


def test_page_de_maintenance_donne_un_message_clair():
    page = httpx.Response(200, html="<title>API Apprentissage – maintenance technique</title>")
    client = httpx.Client(base_url=collecte.URL_API, transport=httpx.MockTransport(lambda requete: page))
    with pytest.raises(collecte.ErreurCollecte, match="maintenance"):
        collecte.lire_export(client, client, pause=lambda s: None)
