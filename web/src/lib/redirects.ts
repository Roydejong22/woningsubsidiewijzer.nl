import fs from "node:fs";
import { dataMap } from "./pad";

type ExportRedirect = { van: string; naar: string; status: number };

/** 301-redirects voor heringedeelde of hernoemde gemeenten, uit export/redirects.json. */
export function leesRedirects() {
  const bestand = `${dataMap()}/redirects.json`;
  if (!fs.existsSync(bestand)) return [];
  const lijst = JSON.parse(fs.readFileSync(bestand, "utf-8")) as ExportRedirect[];
  return lijst.map((r) => ({
    source: r.van,
    destination: r.naar,
    permanent: r.status === 301 || r.status === 308,
  }));
}
