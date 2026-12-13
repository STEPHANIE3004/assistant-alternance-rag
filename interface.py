"""Interface web de l'assistant (Streamlit). Elle interroge l'API, qui doit tourner à côté.

Lancement : streamlit run interface.py  (l'adresse de l'API se change avec la variable API_URL)
"""

import os

import httpx
import streamlit as st

from assistant_rag.affichage import NOMS_DOMAINES, STYLE, carte

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000")
TOUS = "Tous"

st.set_page_config(page_title="Assistant alternance", page_icon="🎓", layout="centered")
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


def demander(question: str, domaine: str, contrat: str) -> tuple[dict | None, str | None]:
    """Envoie la question à /ask. Renvoie (réponse, None) ou (None, message d'erreur)."""
    corps = {"question": question, "domaine": None if domaine == TOUS else domaine,
             "contrat": None if contrat == TOUS else contrat}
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

st.title("🎓 Assistant alternance")
st.caption("Posez une question sur les offres d'alternance : la réponse cite les offres dont elle vient.")

etat = sante()
if etat is None:
    st.error(f"L'API ne répond pas ({API_URL}). Lance-la avec : python scripts/lancer_api.py")
elif etat["probleme_llm"]:
    st.warning(f"LLM non configuré : {etat['probleme_llm']}")

# --- Question --------------------------------------------------------------------------------------

with st.form("question"):
    question = st.text_input("Votre question", placeholder="Ex. : Quelles alternances en data à Paris ?")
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
