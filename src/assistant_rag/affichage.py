"""Mise en forme des sources pour l'interface : cartes HTML cliquables.

Le texte des offres vient de l'extérieur : tout est échappé avant d'être inséré dans le HTML, et seuls
les liens http(s) sont acceptés. Une offre ne peut donc pas injecter de code dans la page.
"""

import html
import re

CODE_POSTAL = re.compile(r"\b\d{5}\b\s*(.+)$")
NOMS_DOMAINES = {"data": "Data", "ia": "IA", "embarque": "Embarqué", "software": "Logiciel", "autre": "Autre métier"}

PAGE_ALTIA = "https://stephanie3004.github.io/assistant-alternance-rag/"

STYLE = """
<style>
.stMainBlockContainer { max-width: 880px; padding-top: 2.5rem; }
.stApp h2, .stApp h3 { font-weight: 800; letter-spacing: -.025em; }
.entete { display: grid; grid-template-columns: 1fr 250px; gap: 28px; align-items: center; margin-bottom: 12px;
          padding: 30px 34px; border-radius: 32px; background: #fff5ec; color: #14163a; }
.entete .logo { font-weight: 800; font-size: 2rem; letter-spacing: -.05em; line-height: 1; color: #2b49f5; }
.entete a.logo { display: inline-block; text-decoration: none !important; }
.entete .retour { display: inline-block; margin-top: 12px; font-weight: 600; color: #14163a !important; }
[data-testid="InputInstructions"] { display: none; }  /* consigne en anglais de Streamlit, le bouton suffit */
.entete .titre-page { margin: 14px 0 12px; font-weight: 800; font-size: clamp(2.1rem, 5vw, 3.1rem); line-height: 1.04;
                      letter-spacing: -.03em; }
.entete .formes { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.entete .formes > * { display: block; width: 100%; aspect-ratio: 1; }
.entete .formes img { object-fit: cover; object-position: 40% 30%; border-radius: 50% 50% 0 50%; margin: 0; }
.stForm { border: 2px solid #e2e3ee; border-radius: 28px; padding: 22px 24px; }
.stFormSubmitButton button { min-height: 52px; font-weight: 700; }
.stAlert > div { border-radius: 20px; }
.carte { display: block; height: 100%; padding: 1.1rem 1.25rem; margin-bottom: .8rem; border-radius: 24px;
         background: #d5dcff; color: #14163a !important; text-decoration: none !important; transition: transform .15s; }
.carte.data { background: #b5e0ff; } .carte.ia { background: #ffb6d5; } .carte.embarque { background: #ffc9b8; }
.carte:hover { transform: translateY(-3px); }
.carte:focus-visible { outline: 3px solid #14163a; outline-offset: 3px; }
.carte .numero { display: inline-grid; place-items: center; width: 1.9rem; height: 1.9rem; margin-right: .5rem;
                 border-radius: 50%; background: #2b49f5; color: #fff; font-weight: 700; font-size: .95rem; }
.carte > span { display: block; }
.carte .titre { font-weight: 700; font-size: 1.1rem; line-height: 1.3; }
.carte .detail { margin-top: .4rem; }
.carte .etiquettes { margin-top: .6rem; }
.carte .etiquette { display: inline-block; margin-right: .3rem; padding: .1rem .7rem; border-radius: 1rem;
                    font-size: .875rem; font-weight: 500; background: #fff; }
.carte .etiquette:first-child { background: #14163a; color: #fff; }
.carte .lien { margin-top: .7rem; font-weight: 600; text-decoration: underline; text-underline-offset: 4px; }
@media (max-width: 640px) { .entete { grid-template-columns: 1fr; padding: 24px; }
                            .entete .formes { grid-template-columns: repeat(4, 1fr); } }
@media (prefers-reduced-motion: reduce) { .carte { transition: none; } }
</style>
"""


def entete(photo: str) -> str:
    """En-tête de la page, aux couleurs d'Altia. `photo` : adresse de l'image, choisie par nous."""
    return (
        '<div class="entete"><div><a class="logo" href="' + PAGE_ALTIA + '" target="_blank" rel="noopener">altia</a>'
        '<div class="titre-page" role="heading" aria-level="1">Pose ta question aux offres</div>'
        "La réponse cite les offres dont elle vient, ou te dit que l'information n'y est pas.<br>"
        f'<a class="retour" href="{PAGE_ALTIA}" target="_blank" rel="noopener">Comparer mon CV aux offres</a></div>'
        f'<div class="formes" aria-hidden="true"><img src="{photo}" alt="">'
        '<span style="background:#ff6b4a;border-radius:0 0 0 100%"></span>'
        '<span style="background:#b5e0ff;border-radius:0 100% 0 0"></span>'
        '<span style="background:#ffb6d5;border-radius:50%"></span></div></div>'
    )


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
    domaine = source.get("domaine") if source.get("domaine") in NOMS_DOMAINES else "autre"  # une classe connue, rien d'autre
    return (
        f'<a class="carte {domaine}" href="{e(lien_sur(source["url"]))}" target="_blank" rel="noopener noreferrer">'
        f'<span class="titre"><span class="numero">{e(source["numero"])}</span>{e(source["titre"])}</span>'
        f'<span class="detail">{e(source["entreprise"]) or "Entreprise non précisée"} · {e(ville(source["lieu"]))}</span>'
        f'<span class="etiquettes">{"".join(f"<span class=etiquette>{e(t)}</span>" for t in etiquettes if t)}</span>'
        f'<span class="lien">Voir l\'offre ↗</span></a>'
    )
