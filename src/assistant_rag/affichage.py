"""Mise en forme des sources pour l'interface : cartes HTML cliquables.

Le texte des offres vient de l'extérieur : tout est échappé avant d'être inséré dans le HTML, et seuls
les liens http(s) sont acceptés. Une offre ne peut donc pas injecter de code dans la page.
"""

import html
import re

CODE_POSTAL = re.compile(r"\b\d{5}\b\s*(.+)$")
NOMS_DOMAINES = {"data": "Data", "ia": "IA", "embarque": "Embarqué", "software": "Software", "autre": "Autre métier"}

STYLE = """
<style>
.carte { display: block; height: 100%; padding: 0.9rem 1rem; margin-bottom: 0.8rem; border-radius: 0.6rem;
         border: 1px solid rgba(128,128,128,0.35); text-decoration: none !important; color: inherit !important;
         transition: border-color .15s, box-shadow .15s; }
.carte:hover { border-color: #4f6bed; box-shadow: 0 2px 10px rgba(79,107,237,0.18); }
.carte .numero { display: inline-block; min-width: 1.6rem; padding: 0 .35rem; margin-right: .4rem; border-radius: .35rem;
                 background: #4f6bed; color: white; font-weight: 600; text-align: center; font-size: .85rem; }
.carte > span { display: block; }
.carte .titre { font-weight: 600; line-height: 1.35; }
.carte .detail { margin-top: .35rem; font-size: .9rem; opacity: .85; }
.carte .etiquettes { margin-top: .45rem; }
.carte .etiquette { display: inline-block; margin-right: .3rem; padding: .05rem .45rem; border-radius: 1rem;
                    font-size: .75rem; background: rgba(128,128,128,0.15); }
.carte .lien { margin-top: .5rem; font-size: .85rem; color: #4f6bed; }
</style>
"""


def ville(lieu: str) -> str:
    """Garde la ville d'une adresse : « 1 rue X 56550 Belz » donne « Belz »."""
    trouve = CODE_POSTAL.search(lieu or "")
    return (trouve.group(1) if trouve else lieu or "").strip() or "Lieu non précisé"


def lien_sur(url: str) -> str:
    """Renvoie l'URL si c'est un lien web, sinon « # » (refuse javascript:, data:, etc.)."""
    return url if re.match(r"^https?://", url or "", re.I) else "#"


def carte(source: dict) -> str:
    """Carte cliquable d'une source : numéro, titre, entreprise, ville, étiquettes et lien.

    Uniquement des <span> dans le lien : Streamlit lit ce HTML comme du Markdown, qui sortirait des <div>
    du lien et casserait la carte.
    """
    e = lambda texte: html.escape(str(texte or ""), quote=True)  # noqa: E731
    etiquettes = [NOMS_DOMAINES.get(source.get("domaine"), source.get("domaine")), source.get("type_contrat")]
    return (
        f'<a class="carte" href="{e(lien_sur(source["url"]))}" target="_blank" rel="noopener noreferrer">'
        f'<span class="titre"><span class="numero">{e(source["numero"])}</span>{e(source["titre"])}</span>'
        f'<span class="detail">{e(source["entreprise"]) or "Entreprise non précisée"} · {e(ville(source["lieu"]))}</span>'
        f'<span class="etiquettes">{"".join(f"<span class=etiquette>{e(t)}</span>" for t in etiquettes if t)}</span>'
        f'<span class="lien">Voir l\'offre ↗</span></a>'
    )
