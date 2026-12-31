// Compare le classement d'Altia aux jugements d'une personne sur de vraies offres.
//   node site/tests/evaluer.mjs offres.json jugements.json cv.txt
// jugements.json : [{ id, note }], avec 2 = je postulerais, 1 = peut-être, 0 = non.
// Ces fichiers contiennent de vraies offres et un CV : ils restent hors de Git.
import { readFileSync } from "node:fs";
import { comparer, lireCv } from "../moteur.js";

const [offres, jugements, texteCv] = process.argv.slice(2).map((f) => readFileSync(f, "utf8"));
const cv = lireCv(texteCv);
const souhaits = { domaines: ["data", "ia", "embarque", "software"], duree: 24, debut: "2027-09", rythme: [2, 2], zone: "france" };
const parId = new Map(JSON.parse(offres).offres.map((o) => [o.id, o]));
const notes = JSON.parse(jugements)
  .map(({ id, note }) => { const r = comparer(cv, parId.get(id), souhaits); return { note, score: r.assezInfo ? r.score : r.score - 1000 }; })
  .sort((a, b) => b.score - a.score)
  .map((x) => x.note);
const dcg = (liste) => liste.slice(0, 10).reduce((s, n, i) => s + (2 ** n - 1) / Math.log2(i + 2), 0);
for (const k of [5, 10]) console.log(`« Je postulerais » dans les ${k} premières : ${notes.slice(0, k).filter((n) => n === 2).length}`);
console.log(`NDCG@10 : ${(dcg(notes) / dcg([...notes].sort((a, b) => b - a))).toFixed(2)}`);
