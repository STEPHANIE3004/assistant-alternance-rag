// Moteur d'Altia : compare un CV à une offre et montre, dans le texte de l'offre, d'où vient chaque point.
// Tout tourne dans le navigateur : le CV ne part sur aucun serveur.
import { COMPETENCES } from "./competences.js";

export const DOMAINES = { data: "Data", ia: "IA", embarque: "Embarqué", software: "Logiciel", autre: "Autre" };
const LISTE = COMPETENCES.map(([nom, domaines, motif]) => ({ nom, domaines: domaines.split(" "), motif: new RegExp(motif, "g") }));

// Même longueur que le texte de départ : une position trouvée ici est valable dans le texte affiché.
export function normaliser(texte) {
  return Array.from(texte, (c) => {
    const simple = c.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    return simple.length === c.length ? simple : c;
  }).join("");
}

export function trouverCompetences(texte) {
  const simple = normaliser(texte);
  const trouvees = new Map();
  for (const { nom, motif } of LISTE) {
    for (const m of simple.matchAll(motif)) {
      if (!m[0]) continue;
      if (!trouvees.has(nom)) trouvees.set(nom, []);
      trouvees.get(nom).push([m.index, m.index + m[0].length]);
    }
  }
  return trouvees;
}

export function lireCv(texte) {
  const trouvees = trouverCompetences(texte);
  const preuves = new Map();
  for (const [nom, places] of trouvees) {
    // La preuve la plus parlante est une phrase (projet, expérience), pas la liste des compétences.
    const phrases = places.map(([debut]) => phraseAutour(texte, debut));
    preuves.set(nom, phrases.sort((a, b) => richesse(b) - richesse(a))[0]);
  }
  const points = { data: 0, ia: 0, embarque: 0, software: 0 };
  for (const { nom, domaines } of LISTE) if (trouvees.has(nom)) for (const d of domaines) points[d] += 1 / domaines.length;
  const meilleur = Math.max(...Object.values(points));
  const domaines = Object.keys(points).filter((d) => points[d] > 0 && points[d] >= meilleur * 0.5);
  return { competences: preuves, domaines };
}

const richesse = (p) => p.split(/\s+/).filter((m) => m.length > 3).length - 3 * (p.match(/[,·|/]/g) || []).length;

function phraseAutour(texte, position) {
  const debut = Math.max(texte.lastIndexOf("\n", position - 1), texte.lastIndexOf(". ", position - 1) + 1) + 1;
  const fins = [texte.indexOf("\n", position), texte.indexOf(". ", position)].filter((i) => i >= 0);
  const phrase = texte.slice(debut, fins.length ? Math.min(...fins) : undefined).replace(/^[\s•\-*]+/, "").trim();
  return phrase.length > 90 ? phrase.slice(0, 87).replace(/\s+\S*$/, "") + "…" : phrase;
}

const N = { un: 1, une: 1, deux: 2, trois: 3, quatre: 4 };
const nombre = (s) => N[s] ?? Number(s);
const QTE = "(\\d{1,2}|un|une|deux|trois|quatre)";
const LIEUX = "(?:en |a l.|a la |au |d.|de )?(ecole|cours|formation|cfa|centre|campus|entreprise)";
const RYTHME = new RegExp(`\\b${QTE} (semaines?|jours?|mois) ?${LIEUX}\\s*(?:/|,|et|puis|-|pour)?\\s*${QTE} (semaines?|jours?|mois) ?${LIEUX}`);
const RYTHME_COURT = new RegExp(`\\b${QTE} ?(semaines?|jours?|mois)\\s*/\\s*${QTE} ?(semaines?|jours?|mois)\\b`);

// Rythme normalisé : { ecole, entreprise, unite, debut, fin }, ou null si l'offre n'en parle pas.
export function lireRythme(texte) {
  const simple = normaliser(texte);
  const long = simple.match(RYTHME);
  if (long && long[2][0] === long[5][0] && (long[3] === "entreprise") !== (long[6] === "entreprise")) {
    const [a, b] = [nombre(long[1]), nombre(long[4])];
    const enEntreprise = long[3] === "entreprise";
    return { ecole: enEntreprise ? b : a, entreprise: enEntreprise ? a : b, unite: long[2][0], debut: long.index, fin: long.index + long[0].length };
  }
  const court = simple.match(RYTHME_COURT);
  if (court && court[2][0] === court[4][0]) {
    // « 1 semaine / 3 semaines » : le temps le plus long est presque toujours en entreprise.
    const [a, b] = [nombre(court[1]), nombre(court[3])];
    return { ecole: Math.min(a, b), entreprise: Math.max(a, b), unite: court[2][0], debut: court.index, fin: court.index + court[0].length };
  }
  return null;
}

const MOIS = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"];
const DEBUT = new RegExp(`(?:debut|demarrage|demarrer|commence\\w*|a partir|a compter|a pourvoir|des|rentree|prise de poste)[^.\\n]{0,30}?\\b(${MOIS.join("|")}|debut|fin|rentree)(?: de)? (20\\d\\d)\\b|\\b(rentree)(?: de)?(?: septembre)? (20\\d\\d)\\b`);

// Date de début écrite dans le texte, quand la fiche de l'offre ne la donne pas : { mois: "2027-01", debut, fin }.
export function lireDebut(texte) {
  const m = normaliser(texte).match(DEBUT);
  if (!m) return null;
  const [mot, annee] = m[3] ? [m[3], m[4]] : [m[1], m[2]];
  const numero = { debut: 1, fin: 12, rentree: 9 }[mot] ?? MOIS.indexOf(mot) + 1;
  return { mois: `${annee}-${String(numero).padStart(2, "0")}`, debut: m.index, fin: m.index + m[0].length };
}

const IDF = ["75", "77", "78", "91", "92", "93", "94", "95"];
export function departement(lieu) {
  const code = (lieu || "").match(/\b(\d{5})\b/);
  return code ? (code[1].startsWith("97") ? code[1].slice(0, 3) : code[1].slice(0, 2)) : null;
}

const mois = (iso) => { const d = new Date(iso); return d.getUTCFullYear() * 12 + d.getUTCMonth(); };

// En dessous, l'offre cite trop peu de compétences pour donner tous les points : une seule reconnue ne suffit pas.
const POIDS_MINIMAL = 4;

// souhaits : { domaines: [], duree: 24, debut: "2027-09", rythme: [2, 2], zone: "france" | "idf" | "75" }
export function comparer(cv, offre, souhaits) {
  const texte = offre.description || "";
  const dansTexte = trouverCompetences(texte);
  const autour = trouverCompetences([offre.titre, ...(offre.competences_attendues || [])].join("\n"));
  const demandees = [...new Set([...autour.keys(), ...dansTexte.keys()])];
  const poids = (nom) => (autour.has(nom) ? 2 : 1); // titre et compétences attendues comptent double
  const acquises = demandees.filter((n) => cv.competences.has(n));
  const manquantes = demandees.filter((n) => !cv.competences.has(n));
  const total = demandees.reduce((s, n) => s + poids(n), 0);

  const criteres = [];
  // points = null : l'offre ne donne pas l'information. On compte la moitié des points et on le signale :
  // une offre vague ne doit ni gagner sur une offre complète, ni être éliminée.
  const ajouter = (nom, max, points, detail) => criteres.push({ nom, max, points: points ?? max / 2, precise: points !== null, detail });
  ajouter("Compétences", 40, total ? (40 * acquises.reduce((s, n) => s + poids(n), 0)) / Math.max(total, POIDS_MINIMAL) : 0,
    total ? `${acquises.length} sur ${demandees.length} dans ton CV${total < POIDS_MINIMAL ? ", mais l'offre en cite trop peu pour conclure" : ""}` : "aucune compétence technique reconnue dans l'offre");
  const dansDomaine = souhaits.domaines.includes(offre.domaine);
  ajouter("Domaine", 20, dansDomaine ? 20 : 0, `${DOMAINES[offre.domaine] || "Autre"}${dansDomaine ? "" : ", hors de tes domaines"}`);
  if (offre.duree_mois) {
    const ecart = Math.abs(offre.duree_mois - souhaits.duree);
    ajouter("Durée", 8, ecart === 0 ? 8 : ecart <= 3 ? 6 : ecart <= 6 ? 4 : 2, `${offre.duree_mois} mois, tu cherches ${souhaits.duree} mois`);
  } else ajouter("Durée", 8, null, "non précisée");
  const debutLu = offre.debut ? null : lireDebut(texte);
  const debut = offre.debut || (debutLu && debutLu.mois + "-01");
  if (debut) {
    const ecart = Math.abs(mois(debut) - mois(souhaits.debut + "-01"));
    ajouter("Date de début", 7, ecart <= 1 ? 7 : ecart <= 3 ? 4 : 0, new Date(debut).toLocaleDateString("fr-FR", { month: "long", year: "numeric", timeZone: "UTC" }));
  } else ajouter("Date de début", 7, null, "non précisée");
  const rythme = lireRythme(texte);
  if (rythme) {
    const [e, t] = souhaits.rythme;
    const pareil = rythme.unite === "s" && rythme.ecole === e && rythme.entreprise === t;
    ajouter("Rythme", 10, pareil ? 10 : 2, `« ${texte.slice(rythme.debut, rythme.fin)} »`);
  } else ajouter("Rythme", 10, null, "non précisé");
  const dep = departement(offre.lieu);
  if (offre.teletravail === "à distance") ajouter("Lieu", 15, 15, "poste à distance");
  else if (!dep && souhaits.zone !== "france") ajouter("Lieu", 15, null, "non précisé");
  else {
    const ok = souhaits.zone === "france" || dep === souhaits.zone || (souhaits.zone === "idf" && IDF.includes(dep));
    const proche = !ok && IDF.includes(dep) && IDF.includes(souhaits.zone);
    ajouter("Lieu", 15, ok ? 15 : proche ? 10 : 0, offre.lieu || "non précisé");
  }

  const score = Math.round(criteres.reduce((s, c) => s + c.points, 0));
  const aVerifier = criteres.filter((c) => !c.precise).map((c) => c.nom);

  const passages = [];
  for (const [nom, places] of dansTexte) for (const [debut, fin] of places) passages.push({ debut, fin, nom, type: cv.competences.has(nom) ? "acquis" : "manquant" });
  if (rythme) passages.push({ debut: rythme.debut, fin: rythme.fin, nom: "Rythme", type: criteres.find((c) => c.nom === "Rythme").points === 10 ? "acquis" : "manquant" });

  return { offre, score, criteres, aVerifier, acquises, manquantes, passages: sansChevauchement(passages), assezInfo: total > 0 };
}

// Deux compétences peuvent partager des mots (« Linux embarqué » et « Linux ») : le passage le plus long gagne.
export function sansChevauchement(passages) {
  const gardes = [];
  for (const p of [...passages].sort((a, b) => b.fin - b.debut - (a.fin - a.debut) || a.debut - b.debut))
    if (gardes.every((g) => p.fin <= g.debut || p.debut >= g.fin)) gardes.push(p);
  return gardes.sort((a, b) => a.debut - b.debut);
}

// Offres encore ouvertes ce jour-là : la page garde la même collecte plusieurs jours, des offres expirent entre-temps.
export function ouvertes(offres, jour = new Date()) {
  return offres.filter((o) => !o.date_expiration || new Date(o.date_expiration) >= jour);
}

export function classer(cv, offres, souhaits) {
  return offres
    .filter((o) => o.type_contrat !== "stage")
    .map((o) => comparer(cv, o, souhaits))
    .sort((a, b) => b.assezInfo - a.assezInfo || b.score - a.score || b.acquises.length - a.acquises.length);
}

// Part des offres des domaines choisis qui demandent chaque compétence absente du CV.
export function competencesATravailler(resultats, souhaits) {
  const base = resultats.filter((r) => r.assezInfo && souhaits.domaines.includes(r.offre.domaine));
  const compte = new Map();
  for (const r of base) for (const n of r.manquantes) compte.set(n, (compte.get(n) || 0) + 1);
  return [...compte].map(([nom, nb]) => ({ nom, nb, sur: base.length, part: Math.round((100 * nb) / base.length) })).sort((a, b) => b.nb - a.nb || a.nom.localeCompare(b.nom, "fr"));
}

// --- Offre collée par le visiteur : on lit dans le texte ce que les champs d'une fiche donneraient ---

const VILLES = { paris: "75000 Paris", lyon: "69000 Lyon", marseille: "13000 Marseille", toulouse: "31000 Toulouse", lille: "59000 Lille", nantes: "44000 Nantes", bordeaux: "33000 Bordeaux", rennes: "35000 Rennes", strasbourg: "67000 Strasbourg", grenoble: "38000 Grenoble", montpellier: "34000 Montpellier", nice: "06000 Nice", "la defense": "92000 La Défense", "boulogne-billancourt": "92100 Boulogne-Billancourt", montrouge: "92120 Montrouge", massy: "91300 Massy", "sophia antipolis": "06560 Sophia Antipolis" };

export function lireLieu(texte) {
  const code = texte.match(/(?<!\d[ .]?)\b((?:0[1-9]|[1-8]\d|9[0-5]|97)\d{3})\b(?!\s*(?:€|euros?|k\b|\d|[a-zà-ÿ]))[ ,-]*([\p{Lu}][\p{L}'’-]+(?:[ -][\p{Lu}][\p{L}'’-]+)*)?/u);
  if (code) return [code[1], code[2]].filter(Boolean).join(" ");
  const simple = normaliser(texte);
  const villes = Object.entries(VILLES).map(([v, lieu]) => [simple.search(new RegExp(`(?<![\\w-])${v}(?![\\w-])`)), lieu]).filter(([i]) => i >= 0).sort((a, b) => a[0] - b[0]);
  if (villes.length) return villes[0][1];
  const dep = texte.match(/([\p{Lu}][\p{L}'’-]+(?:[ -][\p{Lu}][\p{L}'’-]+)*) ?\((0[1-9]|[1-8]\d|9[0-5])\)/u);
  return dep ? `${dep[2]}000 ${dep[1]}` : "";
}

// Une offre dit souvent « 12 à 24 mois » : on garde la durée la plus proche de celle qui est cherchée.
export function lireDuree(texte, voulue = 24) {
  const simple = normaliser(texte);
  const trouvees = [];
  const garder = (m, n) => { if (!/experience|stage de/.test(simple.slice(Math.max(0, m.index - 22), m.index) + simple.slice(m.index + m[0].length, m.index + m[0].length + 16))) trouvees.push(n); };
  for (const m of simple.matchAll(/\b(?:(12|18|24|36) ?(?:a|ou|\/|-) ?)?(12|18|24|30|36) mois\b/g)) { if (m[1]) garder(m, Number(m[1])); garder(m, Number(m[2])); }
  for (const m of simple.matchAll(/(?:duree|contrat|alternance|apprentissage)[^.\n]{0,30}?\b(1|un|2|deux|3|trois) ans?\b/g)) garder(m, 12 * (N[m[1]] ?? Number(m[1])));
  return trouvees.length ? trouvees.sort((a, b) => Math.abs(a - voulue) - Math.abs(b - voulue))[0] : null;
}

// Le titre dit presque toujours le domaine ; les outils cités ne servent que s'il est vague.
const TITRES = {
  ia: /\bia\b|\bi\.a\b|\bai\b|intelligence artificielle|machine learning|deep learning|\bllm\b|\bnlp\b/,
  data: /\bdata|\bdonnees\b|\bbi\b|business intelligence|decisionnel|statisti/,
  embarque: /embarque|firmware|electronique|robot|\biot\b|\bfpga\b|automatis|temps reel/,
  software: /develop|logiciel|software|full.?stack|back.?end|front.?end|\bweb\b|devops|informati|\bapplicati/,
};
export function lireDomaines(titre, texte) {
  const simple = normaliser(titre);
  const duTitre = Object.keys(TITRES).filter((d) => TITRES[d].test(simple));
  return duTitre.length ? duTitre : lireCv(texte).domaines;
}

export function lireOffre(texte, cv, souhaits) {
  const lignes = texte.trim().split("\n");
  const courte = lignes[0].trim().length <= 120 && lignes.length > 1;
  const domaines = lireDomaines(courte ? lignes[0] : texte.slice(0, 120), texte);
  return {
    id: "collee", collee: true, titre: courte ? lignes[0].trim() : "Ton offre", entreprise: "", description: (courte ? lignes.slice(1).join("\n") : texte).trim(),
    domaine: domaines.find((d) => souhaits.domaines.includes(d)) || domaines[0] || "autre",
    lieu: lireLieu(texte), duree_mois: lireDuree(texte, souhaits.duree), type_contrat: "alternance", competences_attendues: [],
  };
}
