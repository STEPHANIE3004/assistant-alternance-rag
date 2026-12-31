import { ouvertes, DOMAINES, classer, comparer, competencesATravailler, lireCv, lireOffre } from "./moteur.js";
import { lireDocx } from "./lecture.js";

const $ = (id) => document.getElementById(id);
const LBA = "https://labonnealternance.apprentissage.beta.gouv.fr";
const PAR_PAGE = 10;
const el = (balise, attributs = {}, ...enfants) => {
  const e = document.createElement(balise);
  for (const [k, v] of Object.entries(attributs)) if (v != null) e.setAttribute(k, v);
  e.append(...enfants.filter((x) => x != null)); // texte ajouté comme texte : une offre ne peut pas injecter de code
  return e;
};

const CV_EXEMPLE = `Camille Exemple, élève ingénieure en informatique (CV fictif)
Projets
Modèle de scoring en Python avec scikit-learn, servi par une API FastAPI dans Docker
Tableau de bord des ventes avec Power BI, alimenté par des requêtes SQL
Station météo sur STM32 programmée en C, capteurs lus en I2C
Compétences : Python, SQL, pandas, C, Git, Linux`;

const lireDonnees = fetch("offres.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((d) => ({ ...d, offres: ouvertes(d.offres) }));
let cv = null;
let affichees = PAR_PAGE;

async function lirePdf(donnees) {
  const pdfjs = await import("./vendor/pdf.min.mjs");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL("vendor/pdf.worker.min.mjs", document.baseURI).href;
  const document_ = await pdfjs.getDocument({ data: donnees }).promise;
  let texte = "";
  for (let n = 1; n <= document_.numPages; n++) {
    const contenu = await (await document_.getPage(n)).getTextContent();
    texte += contenu.items.map((i) => i.str + (i.hasEOL ? "\n" : "")).join("") + "\n";
  }
  return texte;
}

async function recevoir(fichier) {
  if (!fichier) return;
  if (fichier.size > 10e6) return dire("Ce fichier dépasse 10 Mo. Essaie une version plus légère.");
  dire("Lecture de ton CV…");
  try {
    const pdf = fichier.type === "application/pdf" || /\.pdf$/i.test(fichier.name);
    const word = /\.docx$/i.test(fichier.name);
    if (!pdf && !word && !/\.txt$/i.test(fichier.name) && fichier.type !== "text/plain") return dire("Altia lit les CV en PDF, en Word (.docx) et en texte. Enregistre le tien dans un de ces formats, puis réessaie.");
    const octets = pdf || word ? new Uint8Array(await fichier.arrayBuffer()) : null;
    await demarrer(pdf ? await lirePdf(octets) : word ? await lireDocx(octets) : await fichier.text());
  } catch (e) {
    console.error(e);
    dire("Ce fichier n'a pas pu être lu. Réessaie avec un autre export PDF.");
  }
}

async function demarrer(texte) {
  if (texte.trim().length < 40) return dire("Altia ne trouve presque aucun texte dans ce fichier. Si ton CV est une image, exporte-le en PDF depuis Word ou Canva.");
  cv = lireCv(texte);
  if (!cv.competences.size) return dire("Aucune compétence technique reconnue dans ce CV. Altia couvre la data, l'IA, l'embarqué et le logiciel.");
  dire("");
  $("domaines").replaceChildren(...["data", "ia", "embarque", "software"].map((d) => {
    const c = el("input", { type: "checkbox", name: "domaine", value: d });
    c.checked = cv.domaines.includes(d);
    return el("label", {}, c, DOMAINES[d]);
  }));
  $("lu").replaceChildren(...[...cv.competences].map(([n, p]) => el("li", {}, el("b", {}, n), el("span", {}, p))));
  $("resultats").hidden = false;
  affichees = PAR_PAGE;
  await afficher();
  // Une offre attendait le CV : on montre d'abord sa comparaison.
  if ($("texte-offre").value.trim() && comparerCollee()) return;
  $("titre-resultats").focus({ preventScroll: true });
  $("resultats").scrollIntoView();
}

const dire = (t) => { $("etat").textContent = t; };

function souhaits() {
  const f = new FormData($("souhaits"));
  return { domaines: f.getAll("domaine"), duree: Number(f.get("duree")), debut: f.get("debut") || "2027-09", rythme: f.get("rythme").split("-").map(Number), zone: f.get("zone") };
}

const large = matchMedia("(min-width: 900px)");
let resultats = [], tous = [], manques = [], choisie = 0, voirVagues = false;

async function afficher() {
  const { offres } = await lireDonnees;
  const s = souhaits();
  tous = classer(cv, offres, s).filter((r) => s.domaines.includes(r.offre.domaine));
  manques = competencesATravailler(tous, s);
  trier();
  const plus = manques[0]?.nb;
  $("manques").replaceChildren(...manques.slice(0, 6).map((m) => {
    const barre = el("i"); barre.style.width = `${(100 * m.nb) / plus}%`;
    return el("li", {}, el("b", {}, m.nom), el("span", { class: "barre-valeur" }, barre), el("span", {}, `${m.nb} offre${m.nb > 1 ? "s" : ""} sur ${m.sur}`));
  }));
  if (!manques.length) $("manques").append(el("li", {}, "Rien à signaler sur ces offres."));
  dessinerListe();
}

// Une offre qui ne cite aucun outil n'a pas de score, mais elle peut convenir : elle a sa propre liste au lieu de finir en bas.
function trier() {
  const vagues = tous.filter((r) => !r.assezInfo), notees = tous.filter((r) => r.assezInfo);
  if (!vagues.length) voirVagues = false;
  if (!notees.length && vagues.length) voirVagues = true;
  resultats = voirVagues ? vagues : notees;
  choisie = 0;
  const n = resultats.length, s = n > 1 ? "s" : "";
  $("titre-resultats").textContent = !tous.length ? "Coche au moins un domaine" : voirVagues ? `${n} offre${s} à lire toi-même` : n === 1 ? "1 offre lue, voici son score" : `${n} offres lues, les meilleures d'abord`;
  $("vagues").replaceChildren();
  if (!vagues.length || !notees.length) return;
  const b = el("button", { type: "button", class: "lien" }, voirVagues ? "Revenir aux offres notées" : "Les voir");
  b.onclick = () => { voirVagues = !voirVagues; affichees = PAR_PAGE; trier(); dessinerListe(); $("titre-resultats").focus({ preventScroll: true }); };
  const v = vagues.length;
  $("vagues").append(voirVagues ? "Elles ne citent aucun outil, donc Altia ne peut pas les noter. " : `${v} autre${v > 1 ? "s" : ""} offre${v > 1 ? "s ne citent" : " ne cite"} aucun outil : Altia ne peut pas ${v > 1 ? "les" : "la"} noter. `, b);
}

function dessinerListe() {
  $("liste").replaceChildren(...resultats.slice(0, affichees).map((r, i) => {
    const o = r.offre;
    const b = el("button", { type: "button", "aria-expanded": String(i === choisie) },
      el("span", { class: "note", style: `--n:${r.assezInfo ? r.score : 0}`, "aria-label": r.assezInfo ? `Score ${r.score} sur 100` : "Offre trop vague pour un score" }, r.assezInfo ? String(r.score) : "?"),
      el("span", {}, el("b", {}, titre(o)), el("small", {}, [o.entreprise, ville(o.lieu)].filter(Boolean).join(", ")),
        el("span", { class: "puces" }, el("i", { class: "domaine" }, DOMAINES[o.domaine]), ...r.acquises.slice(0, 3).map((n) => el("i", { class: "oui" }, n)), ...r.manquantes.slice(0, 1).map((n) => el("i", { class: "non" }, n)))));
    b.onclick = () => choisir(i === choisie && !large.matches ? -1 : i);
    return el("li", { class: o.domaine }, b);
  }));
  if (resultats.length > affichees) {
    const b = el("button", { type: "button", class: "suite" }, "Voir les offres suivantes");
    b.onclick = () => { affichees += PAR_PAGE; dessinerListe(); };
    $("liste").append(el("li", { class: "suite" }, b));
  }
  choisir(large.matches ? Math.max(choisie, 0) : choisie);
}

// Sur ordinateur l'offre s'ouvre à côté de la liste, sur téléphone juste sous la ligne touchée.
function choisir(i) {
  choisie = i;
  const lignes = [...$("liste").querySelectorAll("li:not(.suite)")];
  $("panneau").replaceChildren();
  lignes.forEach((l, n) => {
    l.querySelector(".offre")?.remove();
    l.firstChild.setAttribute("aria-expanded", String(n === i));
    if (n === i && !large.matches) l.append(carte(resultats[i]));
  });
  if (large.matches && resultats[i]) $("panneau").append(carte(resultats[i]));
}
large.addEventListener("change", () => { if (cv) choisir(Math.max(choisie, 0)); });

const titre = (o) => o.titre.replace(/^[^\p{L}\p{N}(\[]+/u, "");
const ville = (lieu) => (lieu || "").replace(/^.*?\b\d{3,5}\b\s*/, "").toLowerCase().replace(/(^|[\s'’-])\p{L}/gu, (c) => c.toUpperCase());

function surligner(texte, passages) {
  const morceaux = [];
  let i = 0;
  for (const p of passages) {
    morceaux.push(texte.slice(i, p.debut), el("mark", { class: p.type, title: p.type === "acquis" ? `${p.nom} : dans ton CV` : `${p.nom} : absent de ton CV` }, texte.slice(p.debut, p.fin)));
    i = p.fin;
  }
  morceaux.push(texte.slice(i));
  return morceaux;
}

function carte(r) {
  const o = r.offre;
  const infos = [o.entreprise, ville(o.lieu), o.duree_mois && `${o.duree_mois} mois`, o.debut && new Date(o.debut).toLocaleDateString("fr-FR", { month: "long", year: "numeric", timeZone: "UTC" })].filter(Boolean);
  const notes = [];
  const preuve = r.acquises.map((n) => [n, cv.competences.get(n)]).sort((a, b) => b[1].length - a[1].length)[0];
  if (preuve) notes.push(el("li", {}, el("b", {}, "Dans ton CV"), `${preuve[0]} : « ${preuve[1]} »`));
  const manque = !o.collee && manques.find((m) => r.manquantes.includes(m.nom));
  if (o.collee && r.manquantes.length) notes.push(el("li", { class: "alerte" }, el("b", {}, "Il te manque"), r.manquantes.join(", ")));
  if (manque) notes.push(el("li", { class: "alerte" }, el("b", {}, "Il te manque"), `${manque.nom}, dans ${manque.nb} offre${manque.nb > 1 ? "s" : ""} sur ${manque.sur}`));
  const duree = r.criteres.find((c) => c.nom === "Durée");
  if (duree.precise && duree.points < duree.max) notes.push(el("li", { class: "alerte" }, el("b", {}, "Attention"), `${duree.detail}`));
  const debut = r.criteres.find((c) => c.nom === "Date de début");
  if (debut.precise && debut.points < 4) notes.push(el("li", { class: "alerte" }, el("b", {}, "Attention"), `début en ${debut.detail}`));
  const verifier = r.aVerifier.map((n) => ({ "Durée": "la durée", "Date de début": "la date de début", "Rythme": "le rythme", "Lieu": "le lieu" })[n]).filter(Boolean);
  if (verifier.length) notes.push(el("li", {}, el("b", {}, "À demander"), `${verifier.join(", ").replace(/, ([^,]*)$/, " et $1")}`));
  const lien = /^https?:\/\//.test(o.url || "") ? o.url : LBA;
  const attendues = o.competences_attendues || [];
  return el("article", { class: `offre ${o.domaine}` },
    el("div", { class: "tete" }, o.collee && r.assezInfo ? el("span", { class: "note", style: `--n:${r.score}`, "aria-label": `Score ${r.score} sur 100` }, String(r.score)) : null, el("h3", {}, titre(o)), el("p", { class: "meta" }, infos.join(", ") || DOMAINES[o.domaine])),
    notes.length ? el("ul", { class: "notes" }, ...notes) : null,
    el("p", { class: "texte" }, ...surligner(o.description, r.passages)),
    attendues.length ? el("p", { class: "attendues" }, `Compétences attendues : ${attendues.join(", ")}`) : null,
    el("details", {}, el("summary", {}, r.assezInfo ? `Pourquoi ${r.score} sur 100` : "Pourquoi pas de score"),
      el("table", { class: "detail" }, ...r.criteres.map((c) => el("tr", {}, el("td", {}, c.nom), el("td", {}, `${Math.round(c.points)} / ${c.max}`), el("td", {}, c.precise ? c.detail : `${c.detail}, moitié des points`))))),
    o.collee ? el("p", { class: "pied" }, "Offre que tu as collée. Elle reste sur ton appareil.")
      : o.source === "Offre fictive" ? el("p", { class: "pied" }, "Offre fictive, écrite pour la démonstration.")
      : el("p", { class: "pied" }, el("a", { class: "bouton", href: lien, target: "_blank", rel: "noopener" }, "Voir l'offre d'origine"), el("span", {}, "Source : ", el("a", { href: LBA, target: "_blank", rel: "noopener" }, "La bonne alternance"), o.source ? ` (${o.source})` : "")));
}

$("fichier").addEventListener("change", (e) => recevoir(e.target.files[0]));
// Offre trouvée ailleurs : copiée par le visiteur, comparée sur place, jamais envoyée.
const OFFRE_EXEMPLE = `Alternance développeur Python et IA
Une entreprise inventée pour l'exemple, à Lyon, cherche son alternant.
Vous développez des services en Python avec FastAPI et Docker.
Vous créez un assistant à base de LLM et écrivez des tests unitaires.
Contrat d'apprentissage de 24 mois, à partir de septembre 2027.
Rythme : 2 semaines école / 2 semaines entreprise.`;
const direOffre = (t) => { $("etat-offre").textContent = t; };
let collee = null;

function dessinerCollee() {
  const r = comparer(cv, lireOffre(collee, cv, souhaits()), souhaits());
  $("collee").replaceChildren(carte(r));
  return r;
}

function comparerCollee() {
  const texte = $("texte-offre").value.trim();
  $("collee").replaceChildren();
  collee = null;
  if (texte.length < 80) { direOffre("Colle le texte complet de l'annonce : il en faut un peu plus pour comparer."); return false; }
  if (!cv) { direOffre("Dépose d'abord ton CV : la comparaison se lancera toute seule."); $("fichier").focus({ preventScroll: true }); $("depot").scrollIntoView({ block: "center" }); return false; }
  collee = texte;
  const r = dessinerCollee();
  direOffre(r.assezInfo ? "" : "Cette annonce ne cite aucun outil qu'Altia connaît : elle ne peut pas la noter.");
  $("collee").scrollIntoView({ block: "start" });
  return true;
}
$("comparer").addEventListener("click", comparerCollee);
$("offre-exemple").addEventListener("click", () => { $("texte-offre").value = OFFRE_EXEMPLE; comparerCollee(); });

$("exemple").addEventListener("click", () => demarrer(CV_EXEMPLE));
$("souhaits").addEventListener("change", () => { affichees = PAR_PAGE; afficher(); if (collee) dessinerCollee(); });
$("souhaits").addEventListener("submit", (e) => e.preventDefault());
const depot = $("depot");
for (const t of ["dragover", "dragleave", "drop"]) depot.addEventListener(t, (e) => { e.preventDefault(); depot.classList.toggle("survol", t === "dragover"); if (t === "drop") recevoir(e.dataTransfer.files[0]); });

lireDonnees.then(({ meta, offres }) => {
  // L'offre posée sur la photo : un court passage qui contient les deux couleurs.
  const exemple = lireCv(CV_EXEMPLE);
  const s = { domaines: ["ia", "data"], duree: 24, debut: "2027-09", rythme: [2, 2], zone: "france" };
  for (const r of classer(exemple, offres, s)) {
    const texte = r.offre.description;
    const ligne = texte.split("\n").find((l) => { const d = texte.indexOf(l); const p = r.passages.filter((x) => x.debut >= d && x.fin <= d + l.length); return l.length < 170 && p.some((x) => x.type === "acquis") && p.some((x) => x.type === "manquant"); });
    if (!ligne) continue;
    const d = texte.indexOf(ligne);
    const ici = r.passages.filter((x) => x.debut >= d && x.fin <= d + ligne.length).map((x) => ({ ...x, debut: x.debut - d, fin: x.fin - d }));
    $("apercu").append(el("b", {}, titre(r.offre)), el("p", {}, ...surligner(ligne, ici).map((m, i) => (i ? m : m.replace(/^[-*•\s]+/, "")))));
    $("note-hero").textContent = r.score;
    break;
  }
  if (!$("apercu").childNodes.length) $("apercu").remove();
  const nb = (d) => offres.filter((o) => o.domaine === d).length;
  $("tuiles").replaceChildren(...["data", "ia", "embarque", "software"].map((d) => el("li", { class: d }, el("img", { src: `img/${d === "software" ? "logiciel" : d}.jpg`, alt: "", loading: "lazy", width: 700, height: 467 }), el("b", {}, DOMAINES[d]), el("span", {}, `${nb(d)} offre${nb(d) > 1 ? "s" : ""}`))));
  if (meta.fictif) $("fictives").append("Ce sont des offres inventées, pour la démonstration. ", el("a", { href: "#coller" }, "Compare plutôt une vraie offre"));
  if (meta.fictif) $("source").textContent = `Version d'essai : ${offres.length} offres fictives, écrites pour la démonstration.`;
  else $("source").append(`${offres.length} offres tech, collectées le ${new Date(meta.date_export).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })}. Données : `, el("a", { href: LBA }, "La bonne alternance"), ".");
}).catch((e) => { console.error(e); dire("Les offres n'ont pas pu être chargées. Recharge la page."); });
