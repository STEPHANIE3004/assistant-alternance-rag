import { DOMAINES, classer, competencesATravailler, lireCv } from "./moteur.js";

const $ = (id) => document.getElementById(id);
const LBA = "https://labonnealternance.apprentissage.beta.gouv.fr";
const PAR_PAGE = 20;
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

const lireDonnees = fetch("offres.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
let cv = null;
let affichees = PAR_PAGE;
let dejaCitees = new Set();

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
    if (!pdf && !/\.txt$/i.test(fichier.name) && fichier.type !== "text/plain") return dire("Altia lit les PDF et les fichiers texte. Enregistre ton CV en PDF, puis réessaie.");
    await demarrer(pdf ? await lirePdf(new Uint8Array(await fichier.arrayBuffer())) : await fichier.text());
  } catch (e) {
    console.error(e);
    dire("Ce fichier n'a pas pu être lu. Réessaie avec un autre export PDF.");
  }
}

async function demarrer(texte) {
  if (texte.trim().length < 40) return dire("Ce PDF ne contient pas de texte, c'est sans doute une image. Exporte ton CV depuis Word ou Canva.");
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
  $("titre-resultats").focus({ preventScroll: true });
  $("resultats").scrollIntoView();
}

const dire = (t) => { $("etat").textContent = t; };

function souhaits() {
  const f = new FormData($("souhaits"));
  return { domaines: f.getAll("domaine"), duree: Number(f.get("duree")), debut: f.get("debut") || "2027-09", rythme: f.get("rythme").split("-").map(Number), zone: f.get("zone") };
}

async function afficher() {
  const { offres } = await lireDonnees;
  const s = souhaits();
  const resultats = classer(cv, offres, s).filter((r) => s.domaines.includes(r.offre.domaine));
  const manques = competencesATravailler(resultats, s);
  $("titre-resultats").textContent = !s.domaines.length ? "Coche au moins un domaine" : resultats.length === 1 ? "1 offre lue dans tes domaines" : `${resultats.length} offres lues dans tes domaines`;
  $("manques").replaceChildren(...manques.slice(0, 6).map((m) => el("li", {}, el("b", {}, m.nom), el("span", {}, `${m.nb} offre${m.nb > 1 ? "s" : ""} sur ${m.sur}`))));
  if (!manques.length) $("manques").append(el("li", {}, "Rien à signaler sur ces offres."));
  dejaCitees = new Set();
  $("liste").replaceChildren(...resultats.slice(0, affichees).map((r) => carte(r, manques)));
  if (resultats.length > affichees) {
    const b = el("button", { type: "button", class: "lien" }, "Voir les offres suivantes");
    b.onclick = () => { affichees += PAR_PAGE; afficher(); };
    $("liste").append(b);
  }
}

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

function carte(r, manques) {
  const o = r.offre;
  const infos = [o.entreprise, o.lieu, o.duree_mois && `${o.duree_mois} mois`, o.debut && new Date(o.debut).toLocaleDateString("fr-FR", { month: "long", year: "numeric", timeZone: "UTC" })].filter(Boolean);
  const notes = [];
  // Une preuve différente d'une offre à l'autre quand c'est possible.
  const preuves = r.acquises.map((n) => [n, cv.competences.get(n)]).sort((a, b) => b[1].length - a[1].length);
  const preuve = preuves.find((x) => !dejaCitees.has(x[1])) || preuves[0];
  if (preuve) dejaCitees.add(preuve[1]);
  if (preuve) notes.push(el("li", {}, `${preuve[0]}, dans ton CV : « ${preuve[1]} »`));
  const manque = manques.find((m) => r.manquantes.includes(m.nom));
  if (manque) notes.push(el("li", { class: "manque" }, `il te manque ${manque.nom}, demandé par ${manque.nb} offre${manque.nb > 1 ? "s" : ""} sur ${manque.sur}`));
  const duree = r.criteres.find((c) => c.nom === "Durée");
  if (duree.points !== null && duree.points < duree.max) notes.push(el("li", { class: "manque" }, `attention, ${duree.detail}`));
  const autour = r.offre.competences_attendues || [];
  const lien = /^https?:\/\//.test(o.url || "") ? o.url : LBA;
  const fictive = o.source === "Offre fictive";
  return el("article", { class: "offre" },
    el("div", { class: "tampon", role: "img", "aria-label": r.assezInfo ? `Score ${r.score} sur 100` : "Pas assez d'informations pour un score" }, el("b", {}, r.assezInfo ? String(r.score) : "?"), r.assezInfo ? "sur 100" : "trop vague"),
    el("h3", {}, o.titre), el("p", { class: "meta" }, infos.join(", ")),
    el("p", { class: "texte" }, ...surligner(o.description, r.passages)),
    autour.length ? el("p", { class: "attendues" }, `Compétences attendues : ${autour.join(", ")}`) : null,
    notes.length ? el("ul", { class: "notes" }, ...notes) : null,
    el("details", {}, el("summary", {}, "Détail du score"),
      el("table", { class: "detail" }, ...r.criteres.map((c) => el("tr", {}, el("td", {}, c.nom), el("td", {}, c.points === null ? "non compté" : `${Math.round(c.points)} / ${c.max}`), el("td", {}, c.detail))))),
    fictive ? el("p", { class: "pied" }, "Offre fictive, écrite pour la démonstration.") : el("p", { class: "pied" }, el("a", { href: lien, target: "_blank", rel: "noopener" }, "Voir l'offre"), ". Source : ", el("a", { href: LBA, target: "_blank", rel: "noopener" }, "La bonne alternance"), o.source && !/bonne alternance/i.test(o.source) ? ` (${o.source})` : ""));
}

$("fichier").addEventListener("change", (e) => recevoir(e.target.files[0]));
$("exemple").addEventListener("click", () => demarrer(CV_EXEMPLE));
$("souhaits").addEventListener("change", () => { affichees = PAR_PAGE; afficher(); });
$("souhaits").addEventListener("submit", (e) => e.preventDefault());
const depot = $("depot");
for (const t of ["dragover", "dragleave", "drop"]) depot.addEventListener(t, (e) => { e.preventDefault(); depot.classList.toggle("survol", t === "dragover"); if (t === "drop") recevoir(e.dataTransfer.files[0]); });

lireDonnees.then(({ meta, offres }) => {
  const vrai = cv; cv = lireCv(CV_EXEMPLE);
  const s = { domaines: ["ia", "data"], duree: 24, debut: "2027-09", rythme: [2, 2], zone: "france" };
  const tous = classer(cv, offres, s);
  const r = tous.find((x) => x.manquantes.length && x.passages.some((p) => p.type === "manquant") && x.passages.some((p) => p.type === "acquis"));
  if (r) $("apercu").append(carte(r, competencesATravailler(tous, s)));
  $("apercu").querySelectorAll("a,summary,details").forEach((n) => n.setAttribute("tabindex", "-1"));
  cv = vrai;
  if (meta.fictif) $("source").textContent = `Version d'essai : ${offres.length} offres fictives, écrites pour la démonstration.`;
  else $("source").append(`${offres.length} offres tech du ${new Date(meta.date_export).toLocaleDateString("fr-FR")}. Données : `, el("a", { href: LBA }, "La bonne alternance"), ", utilisées avec l'accord de son équipe.");
}).catch(() => dire("Les offres n'ont pas pu être chargées. Recharge la page."));
