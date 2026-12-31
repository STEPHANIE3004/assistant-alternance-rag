// Lit le texte d'un CV Word (.docx) dans le navigateur, sans bibliothèque : un .docx est une archive zip
// dont le fichier word/document.xml contient le texte.
export async function lireDocx(donnees) {
  const xml = new TextDecoder().decode(await extraire(donnees, "word/document.xml"));
  return texteDuXml(xml);
}

export function texteDuXml(xml) {
  return xml
    .replace(/<mc:Fallback>[\s\S]*?<\/mc:Fallback>/g, "") // copie des zones de texte pour les anciens Word
    .replace(/<w:instrText[\s\S]*?<\/w:instrText>/g, "")
    .replace(/<w:tab\/>/g, " ")
    .replace(/<w:br[^>]*\/>|<\/w:p>/g, "\n")
    .replace(/<[^>]+>/g, "")
    .replace(/&#x([0-9a-f]+);/gi, (_, n) => String.fromCodePoint(parseInt(n, 16)))
    .replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(Number(n)))
    .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, "&")
    .replace(/\n{3,}/g, "\n\n").trim();
}

async function extraire(octets, nom) {
  const vue = new DataView(octets.buffer, octets.byteOffset, octets.byteLength);
  let fin = octets.length - 22;
  while (fin >= 0 && vue.getUint32(fin, true) !== 0x06054b50) fin--;
  if (fin < 0) throw new Error("Ce fichier n'est pas un .docx");
  let p = vue.getUint32(fin + 16, true);
  for (let n = vue.getUint16(fin + 10, true); n > 0; n--) {
    const [methode, taille, lNom, lExtra, lNote, place] = [vue.getUint16(p + 10, true), vue.getUint32(p + 20, true), vue.getUint16(p + 28, true), vue.getUint16(p + 30, true), vue.getUint16(p + 32, true), vue.getUint32(p + 42, true)];
    if (new TextDecoder().decode(octets.subarray(p + 46, p + 46 + lNom)) === nom) {
      const debut = place + 30 + vue.getUint16(place + 26, true) + vue.getUint16(place + 28, true);
      const brut = octets.subarray(debut, debut + taille);
      if (methode === 0) return brut;
      return new Uint8Array(await new Response(new Blob([brut]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer());
    }
    p += 46 + lNom + lExtra + lNote;
  }
  throw new Error(`${nom} est absent du fichier`);
}
