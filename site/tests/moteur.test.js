import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { lireOffre, lireDuree, lireLieu, ouvertes, classer, comparer, competencesATravailler, departement, lireCv, lireDebut, lireRythme, normaliser, sansChevauchement, trouverCompetences } from "../moteur.js";
import { lireDocx } from "../lecture.js";
import zlib from "node:zlib";

const noms = (t) => [...trouverCompetences(t).keys()];
const S = { domaines: ["data", "ia"], duree: 24, debut: "2027-09", rythme: [2, 2], zone: "france" };
const offre = (o) => ({ titre: "Data Analyst", domaine: "data", type_contrat: "alternance", lieu: "75013 Paris", debut: "2027-09-06T00:00:00.000Z", duree_mois: 24, competences_attendues: [], description: "", ...o });

test("normaliser garde la longueur, donc les positions", () => {
  for (const t of ["Élève à l'école, œuvre", "Ingénieur·e 👩‍💻 Python"]) assert.equal(normaliser(t).length, t.length);
});
test("les positions désignent le vrai texte", () => {
  const t = "Contrôle qualité en Python, puis Power BI.";
  const [[a, b]] = trouverCompetences(t).get("Power BI");
  assert.equal(t.slice(a, b), "Power BI");
});
test("C, C++ et C# sont distingués", () => {
  assert.deepEqual(noms("Programmer en C sur carte"), ["C"]);
  assert.deepEqual(noms("Développer en C++"), ["C++"]);
  assert.deepEqual(noms("Développer en C#"), ["C# / .NET"]);
  assert.deepEqual(noms("C'est un poste en R&D, permis B ou C.E."), []);
  assert.deepEqual(noms("Vous serez au cœur des projets"), []);
});
test("pas de faux amis", () => {
  assert.deepEqual(noms("Vous créez un tableau de bord"), []);
  assert.deepEqual(noms("Un environnement réactif, vous pouvez (can) progresser"), []);
  assert.deepEqual(noms("Développeur JavaScript"), ["JavaScript"]);
  assert.deepEqual(noms("Profil GitHub apprécié"), []);
  assert.deepEqual(noms("Tableau de bord RH en temps réel"), []);
  assert.deepEqual(noms("Logiciels à forte contrainte temps réel"), ["Temps réel"]);
});
test("variantes et synonymes", () => {
  assert.deepEqual(noms("PostgreSQL"), ["SQL"]);
  assert.deepEqual(noms("scikit-learn"), ["Machine learning"]);
  assert.deepEqual(noms("ELT et ETL"), ["ETL"]);
  assert.deepEqual(noms("Tableau, Qlik"), ["Tableau", "Qlik"]);
});
test("rythme : formes longues, courtes et absentes", () => {
  const r = (t) => { const x = lireRythme(t); return x && [x.ecole, x.entreprise, x.unite]; };
  assert.deepEqual(r("Rythme : 2 semaines école / 2 semaines entreprise"), [2, 2, "s"]);
  assert.deepEqual(r("trois semaines en entreprise et une semaine en formation"), [1, 3, "s"]);
  assert.deepEqual(r("3 jours / 2 jours"), [2, 3, "j"]);
  assert.equal(r("Deux jours de télétravail par semaine"), null);
});
test("date de début écrite dans le texte", () => {
  const d = (t) => lireDebut(t)?.mois ?? null;
  assert.equal(d("Contrat : Alternance de 12 mois à partir de janvier 2027."), "2027-01");
  assert.equal(d("démarrage fin 2026 ou début 2027"), "2026-12");
  assert.equal(d("Alternance pour la rentrée 2027"), "2027-09");
  assert.equal(d("Début septembre 2027"), "2027-09");
  assert.equal(d("changement d'ERP prévu en 2027"), null);
  assert.equal(d("entreprise créée en janvier 2020"), null);
});
test("département, Corse et outre-mer compris", () => {
  assert.equal(departement("75013 Paris"), "75");
  assert.equal(departement("97400 Saint-Denis"), "974");
  assert.equal(departement("Lyon"), null);
});
test("le CV donne la preuve de chaque compétence", () => {
  const cv = lireCv("Compétences : Python, SQL, Docker, Git\nAssistant qui répond sur 7 693 offres avec Python et ChromaDB");
  assert.match(cv.competences.get("Python"), /7 693 offres/);
});
test("score parfait quand tout correspond", () => {
  const r = comparer(lireCv("Python et SQL"), offre({ competences_attendues: ["Python", "SQL"], description: "Python et SQL. 2 semaines école / 2 semaines entreprise" }), S);
  assert.equal(r.score, 100);
});
test("une information absente donne la moitié des points et se signale", () => {
  const r = comparer(lireCv("Python"), offre({ description: "Python", duree_mois: null, debut: null }), S);
  assert.equal(r.criteres.find((c) => c.nom === "Rythme").points, 5);
  assert.deepEqual(r.aVerifier, ["Durée", "Date de début", "Rythme"]);
});
test("une offre vague ne dépasse pas une offre complète", () => {
  const cv = lireCv("Python SQL Power BI Docker");
  const vague = comparer(cv, offre({ description: "Python", duree_mois: null, debut: null }), S);
  const complete = comparer(cv, offre({ competences_attendues: ["Python", "SQL"], description: "Power BI" }), S);
  assert.ok(vague.score < 60 && complete.score > 90);
});
test("titre et compétences attendues comptent double", () => {
  const r = comparer(lireCv("Python"), offre({ competences_attendues: ["Python"], description: "Python, Spark, Airflow" }), S);
  assert.equal(r.criteres[0].points, 20);
});
test("surlignages sans chevauchement et bien typés", () => {
  const r = comparer(lireCv("Linux"), offre({ domaine: "embarque", description: "Linux embarqué avec Yocto" }), S);
  assert.deepEqual(r.passages.map((p) => [p.nom, p.type]), [["Linux embarqué", "manquant"], ["Linux embarqué", "manquant"]]);
  assert.equal(sansChevauchement([{ debut: 0, fin: 5 }, { debut: 3, fin: 12 }]).length, 1);
});
test("les stages sont écartés et les offres sans compétence passent en dernier", () => {
  const rs = classer(lireCv("Python"), [offre({ titre: "Assistant", description: "Accueil" }), offre({ titre: "Stage", type_contrat: "stage" }), offre({ description: "Python et Spark" })], S);
  assert.equal(rs.length, 2);
  assert.equal(rs[1].assezInfo, false);
});
test("compétences à travailler, en part des offres du domaine", () => {
  const rs = classer(lireCv("Python"), [offre({ description: "Python Spark" }), offre({ description: "Python" }), offre({ domaine: "autre", description: "Excel" })], S);
  assert.deepEqual(competencesATravailler(rs, S), [{ nom: "Spark", nb: 1, sur: 2, part: 50 }]);
});
test("offres d'exemple : un profil data place une offre data en tête", () => {
  const { offres } = JSON.parse(readFileSync(new URL("../../data/exemple/offres.json", import.meta.url)));
  const cv = lireCv("Data analyst : Python, pandas, SQL, Power BI, Airflow");
  const rs = classer(cv, offres, S);
  assert.equal(rs[0].offre.domaine, "data");
  for (const r of rs) for (const p of r.passages) assert.ok(p.fin <= r.offre.description.length);
});

test("une offre expirée disparaît, une offre sans date reste", () => {
  const offres = [{ id: "a", date_expiration: "2027-01-10T00:00:00Z" }, { id: "b", date_expiration: null }, { id: "c", date_expiration: "2027-02-01T00:00:00Z" }];
  assert.deepEqual(ouvertes(offres, new Date("2027-01-15")).map((o) => o.id), ["b", "c"]);
});

test("offre collée : titre, lieu, durée et domaine lus dans le texte", () => {
  const cv = lireCv("Python, FastAPI, Docker, Git");
  const s = { domaines: ["ia", "software"], duree: 24, debut: "2027-09", rythme: [2, 2], zone: "france" };
  const o = lireOffre("Développeur Python en alternance\nÀ Lyon, avec FastAPI et Docker.\nContrat de 12 à 24 mois dès septembre 2027.\nRythme : 2 semaines école / 2 semaines entreprise.", cv, s);
  assert.equal(o.titre, "Développeur Python en alternance");
  assert.equal(o.lieu, "69000 Lyon");
  assert.equal(o.duree_mois, 24);
  const r = comparer(cv, o, s);
  assert.deepEqual(r.aVerifier, []);
  assert.equal(r.score, 100);
});

test("durée : ni l'expérience demandée, ni un rythme", () => {
  assert.equal(lireDuree("Une expérience de 6 mois est un plus"), null);
  assert.equal(lireDuree("2 ans d'expérience"), null);
  assert.equal(lireDuree("Alternance d'une durée de 2 ans"), 24);
  assert.equal(lireDuree("Contrat d'un an, soit 12 mois", 24), 12);
});

test("lieu : un salaire n'est pas un code postal", () => {
  assert.equal(lireLieu("Salaire de 35000 € par an"), "");
  assert.equal(lireLieu("Salaire : 35 000 euros. Poste à Massy"), "91300 Massy");
  assert.equal(lireLieu("Poste basé à 78280 Guyancourt"), "78280 Guyancourt");
  assert.equal(lireLieu("Issy-les-Moulineaux (92)").slice(0, 2), "92");
});

test("CV Word : le texte sort de l'archive, paragraphe par paragraphe", async () => {
  const xml = Buffer.from("<w:document><w:p><w:r><w:t>Python &amp; SQL</w:t></w:r></w:p><w:p><w:r><w:t>Docker</w:t></w:r></w:p></w:document>");
  const nom = Buffer.from("word/document.xml"), corps = zlib.deflateRawSync(xml);
  const local = Buffer.alloc(30); local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(nom.length, 26);
  const central = Buffer.alloc(46); central.writeUInt32LE(0x02014b50, 0); central.writeUInt16LE(8, 10); central.writeUInt32LE(corps.length, 20); central.writeUInt16LE(nom.length, 28);
  const fin = Buffer.alloc(22); fin.writeUInt32LE(0x06054b50, 0); fin.writeUInt16LE(1, 10); fin.writeUInt32LE(30 + nom.length + corps.length, 16);
  assert.equal(await lireDocx(new Uint8Array(Buffer.concat([local, nom, corps, central, nom, fin]))), "Python & SQL\nDocker");
});
