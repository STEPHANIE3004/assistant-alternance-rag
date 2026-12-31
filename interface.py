"""Interface web de l'assistant (Streamlit).

Deux modes :
- normal : elle interroge l'API, qui tourne à côté (adresse dans la variable API_URL) ;
- démo (MODE_DEMO=1, en variable d'environnement ou dans les secrets Streamlit) : elle fait tout
  elle-même, sur les offres de la page Altia, avec un quota de questions. C'est le mode de la démo en ligne.

Lancement : streamlit run interface.py
"""

import os
import sys
from pathlib import Path

import httpx
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

try:
    import assistant_rag  # noqa: F401  (installé avec « pip install -e . »)
except ModuleNotFoundError:
    # Streamlit Community Cloud installe requirements.txt, pas le projet lui-même : on lit le code dans src/.
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from assistant_rag.affichage import NOMS_DOMAINES, STYLE, carte  # noqa: E402

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000")
TOUS = "Tous"


def secret(nom: str) -> str | None:
    """Valeur d'un secret Streamlit (démo en ligne), ou None s'il n'y a pas de fichier de secrets."""
    try:
        valeur = st.secrets.get(nom)
    except StreamlitSecretNotFoundError:
        return None
    return None if valeur is None else str(valeur)


MODE_DEMO = (os.environ.get("MODE_DEMO") or secret("MODE_DEMO") or "").strip().lower() in ("1", "oui", "true")

st.set_page_config(page_title="Altia, pose ta question", page_icon="🔎", layout="centered")
st.markdown(STYLE, unsafe_allow_html=True)  # style des cartes, écrit par nous : pas de contenu extérieur

# Streamlit sert sa page avec lang="en" : le navigateur la croit en anglais et propose de la « traduire »
# (« Demander » devenait « Demandeur »). Ce court script, écrit par nous, déclare la page en français
# et interdit sa traduction automatique (attribut translate="no" et balise meta notranslate de Google).
st.html(
    """<script>
    const racine = document.documentElement;
    racine.lang = "fr";
    racine.setAttribute("translate", "no");
    racine.classList.add("notranslate");
    if (!document.querySelector('meta[name="google"]')) {
      const meta = document.createElement("meta");
      meta.name = "google";
      meta.content = "notranslate";
      document.head.appendChild(meta);
    }
    </script>""",
    unsafe_allow_javascript=True,
)


@st.cache_data(ttl=30, show_spinner=False)
def sante() -> dict | None:
    """Interroge /health ; None si l'API ne répond pas."""
    try:
        return httpx.get(f"{API_URL}/health", timeout=5).json()
    except httpx.HTTPError:
        return None


@st.cache_resource(show_spinner="Chargement du modèle et des offres…")
def services_demo() -> dict:
    """Mode démo : modèle d'embeddings, index fictif et client LLM, chargés une fois pour tous les visiteurs."""
    from assistant_rag.demo import Quota, preparer_index_demo
    from assistant_rag.indexation import EncodeurE5
    from assistant_rag.llm import ErreurLLM, depuis_env

    from dotenv import load_dotenv

    # La clé vient des secrets Streamlit (démo en ligne) ou du fichier .env (essai sur son poste).
    for cle in ("LLM_FOURNISSEUR", "LLM_URL", "LLM_MODELE", "LLM_API_KEY", "LLM_OFFRES_REELLES"):
        if cle not in os.environ and (valeur := secret(cle)):
            os.environ[cle] = valeur
    load_dotenv(Path(__file__).resolve().parent / ".env")  # ne remplace pas ce qui vient des secrets
    encodeur = EncodeurE5()
    collection, offres = preparer_index_demo(encodeur)
    services = {"encodeur": encodeur, "collection": collection, "offres": offres, "quota": Quota()}
    try:
        services["llm"], services["probleme_llm"] = depuis_env(), None
    except ErreurLLM as erreur:
        services["llm"], services["probleme_llm"] = None, f"{erreur} (en ligne : dans les secrets de l'application)"
    return services


def demander_demo(question: str, domaine: str | None, contrat: str | None) -> tuple[dict | None, str | None]:
    """Mode démo : répond sans API, dans la limite des quotas."""
    from assistant_rag.demo import QUESTIONS_PAR_SESSION
    from assistant_rag.llm import ErreurLLM
    from assistant_rag.reponse import repondre

    if not 3 <= len(question) <= 500:  # mêmes limites que l'API
        return None, "La question doit faire entre 3 et 500 caractères."
    services = services_demo()
    if services["llm"] is None:
        return None, f"LLM non configuré : {services['probleme_llm']}"
    posees = st.session_state.get("questions_posees", 0)
    if posees >= QUESTIONS_PAR_SESSION:
        return None, f"Limite de la démo atteinte : {QUESTIONS_PAR_SESSION} questions par visite."
    if not services["quota"].prendre():
        minutes = max(1, round(services["quota"].attente() / 60))
        return None, f"La démo a reçu beaucoup de questions : réessaie dans {minutes} min."
    st.session_state.questions_posees = posees + 1
    try:
        return repondre(question, services["collection"], services["encodeur"], services["llm"],
                        domaine=domaine, contrat=contrat,
                        offres_reelles_autorisees=os.environ.get("LLM_OFFRES_REELLES", "").strip().lower() == "oui"), None
    except ErreurLLM as erreur:  # y compris le garde-fou, si LLM_OFFRES_REELLES ne vaut pas « oui »
        return None, str(erreur)


def demander(question: str, domaine: str, contrat: str) -> tuple[dict | None, str | None]:
    """Envoie la question à /ask (ou la traite sur place en mode démo).

    Renvoie (réponse, None) ou (None, message d'erreur)."""
    corps = {"question": question, "domaine": None if domaine == TOUS else domaine,
             "contrat": None if contrat == TOUS else contrat}
    if MODE_DEMO:
        return demander_demo(**corps)
    try:
        reponse = httpx.post(f"{API_URL}/ask", json=corps, timeout=120)
    except httpx.HTTPError:
        return None, f"L'API ne répond pas à l'adresse {API_URL}. Lance-la avec : python scripts/lancer_api.py"
    if reponse.status_code == 200:
        return reponse.json(), None
    detail = reponse.json().get("detail") if "json" in reponse.headers.get("content-type", "") else reponse.text
    if reponse.status_code == 422:
        detail = "La question doit faire entre 3 et 500 caractères."
    return None, str(detail)


# --- En-tête ---------------------------------------------------------------------------------------

st.markdown(
    '<div style="background:#eef3fe;border-radius:14px;padding:26px 30px;margin-bottom:18px">'
    '<div style="font-weight:800;font-size:1.2rem">altia</div>'
    '<h1 style="padding:6px 0 4px;font-weight:800">Pose ta question aux offres</h1>'
    "La réponse cite les offres dont elle vient, ou te dit que l'information n'y est pas.</div>",
    unsafe_allow_html=True,  # texte écrit par nous
)

if MODE_DEMO:
    infos = services_demo()["offres"]
    if infos["fictif"]:
        st.info(f"Démo sur {infos['nombre']} offres **fictives** (entreprises et postes inventés), limitée à quelques questions par visite.")
    else:
        st.info(
            f"{infos['nombre']} offres tech de [La bonne alternance](https://labonnealternance.apprentissage.beta.gouv.fr), "
            f"collectées le {infos['date']}. Quelques questions par visite. Vérifie toujours sur l'offre d'origine."
        )
    if services_demo()["probleme_llm"]:
        st.warning(f"LLM non configuré : {services_demo()['probleme_llm']}")
else:
    etat = sante()
    if etat is None:
        st.error(f"L'API ne répond pas ({API_URL}). Lance-la avec : python scripts/lancer_api.py")
    elif etat["probleme_llm"]:
        st.warning(f"LLM non configuré : {etat['probleme_llm']}")

# --- Question --------------------------------------------------------------------------------------

with st.form("question"):
    question = st.text_input(
        "Ta question", placeholder="Ex. : Quelles alternances en data à Paris ?", max_chars=500
    )
    colonne_domaine, colonne_contrat = st.columns(2)
    domaine = colonne_domaine.selectbox(
        "Domaine", [TOUS, *NOMS_DOMAINES], format_func=lambda d: NOMS_DOMAINES.get(d, d)
    )
    contrat = colonne_contrat.selectbox(
        "Type de contrat", [TOUS, "alternance", "stage"], format_func=lambda c: c if c == TOUS else c.capitalize()
    )
    envoye = st.form_submit_button("Demander", type="primary", width="stretch")

if envoye and question.strip():
    with st.spinner("Recherche des offres et rédaction de la réponse…"):
        st.session_state.resultat, st.session_state.erreur = demander(question.strip(), domaine, contrat)

# --- Réponse et sources ----------------------------------------------------------------------------

if st.session_state.get("erreur"):
    st.error(st.session_state.erreur)
elif resultat := st.session_state.get("resultat"):
    st.subheader("Réponse")
    if resultat["refus"]:
        st.info(resultat["reponse"])
    else:
        st.markdown(resultat["reponse"])  # Streamlit n'interprète pas le HTML ici : texte du LLM sans risque
    if resultat["non_appuyee"]:
        st.warning("Cette réponse ne cite aucune offre : elle n'est appuyée par aucune source.")
    if resultat["citations_inventees"]:
        st.warning(f"La réponse cite des numéros d'offre qui n'existent pas : {resultat['citations_inventees']}")

    if resultat["sources_citees"]:
        st.subheader("Sources")
        colonnes = st.columns(2)
        for i, source in enumerate(resultat["sources_citees"]):
            colonnes[i % 2].markdown(carte(source), unsafe_allow_html=True)  # carte() échappe tout le texte

    autres = [s for s in resultat["sources_lues"] if s not in resultat["sources_citees"]]
    if autres:
        with st.expander(f"Autres offres consultées ({len(autres)})"):
            for source in autres:
                st.markdown(f"[{source['numero']}] [{source['titre']}]({source['url']}) — {source['entreprise']}")
    if resultat["modele"]:
        st.caption(f"Réponse rédigée par {resultat['modele']}.")
