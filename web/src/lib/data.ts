import fs from "node:fs";
import path from "node:path";
import { cache } from "react";
import { dataMap } from "./pad";
import type {
  GemeentePagina,
  Manifest,
  MaatregelPagina,
  MaatregelSlug,
  OverzichtPagina,
  ProvinciePagina,
  SubcategoriePagina,
} from "./types";

// Alle data komt uit de JSON-export van de scraper en wordt bij de build gelezen.

export const MAATREGELEN: { slug: MaatregelSlug; naam: string; kort: string }[] = [
  { slug: "isolatie", naam: "Isolatie", kort: "Dak, gevel, vloer en spouwmuur" },
  { slug: "zonnepanelen", naam: "Zonnepanelen", kort: "Zonnepanelen en zonneboilers" },
  { slug: "kozijnen-glas", naam: "Kozijnen en glas", kort: "HR++- en triple glas, isolerende kozijnen" },
  { slug: "thuisbatterij", naam: "Thuisbatterij", kort: "Opslag van zelf opgewekte stroom" },
  { slug: "warmtepomp", naam: "Warmtepomp", kort: "Hybride en volledig elektrische warmtepompen" },
  { slug: "monument", naam: "Monument", kort: "Onderhoud en verduurzaming van monumenten" },
];

const SLUG = /^[a-z0-9-]+$/;

function lees<T>(relatief: string): T | null {
  const bestand = path.join(dataMap(), relatief);
  if (!fs.existsSync(bestand)) return null;
  return JSON.parse(fs.readFileSync(bestand, "utf-8")) as T;
}

function veilig(slug: string): boolean {
  return SLUG.test(slug);
}

export function isMaatregel(slug: string): slug is MaatregelSlug {
  return MAATREGELEN.some((m) => m.slug === slug);
}

export const manifest = cache((): Manifest => {
  const m = lees<Manifest>("pages_manifest.json");
  if (!m) {
    throw new Error(
      `Geen pages_manifest.json gevonden in ${dataMap()}. Draai eerst \`subsidie-scraper export\` of zet DATA_DIR.`,
    );
  }
  return m;
});

export const overzicht = cache(() => lees<OverzichtPagina>("gemeente-overzicht/index.json"));

export const gemeente = cache((slug: string) =>
  veilig(slug) ? lees<GemeentePagina>(`gemeente/${slug}.json`) : null,
);

export const provincie = cache((slug: string) =>
  veilig(slug) ? lees<ProvinciePagina>(`provincie/${slug}.json`) : null,
);

export const maatregel = cache((slug: string) =>
  isMaatregel(slug) ? lees<MaatregelPagina>(`maatregel/${slug}.json`) : null,
);

export const subcategorie = cache((maatregelSlug: string, gemeenteSlug: string) =>
  isMaatregel(maatregelSlug) && veilig(gemeenteSlug)
    ? lees<SubcategoriePagina>(`subcategorie/${maatregelSlug}/${gemeenteSlug}.json`)
    : null,
);

/** Slugs uit het manifest, per paginatype. */
export function slugs(paginatype: string): string[] {
  return manifest()
    .paginas.filter((p) => p.paginatype === paginatype)
    .map((p) => p.url.split("/").filter(Boolean).at(-1)!)
    .filter(Boolean);
}

export function subcategorieParams(): { maatregel: string; gemeente: string }[] {
  return manifest()
    .paginas.filter((p) => p.paginatype === "subcategorie")
    .map((p) => {
      const [m, g] = p.url.split("/").filter(Boolean);
      return { maatregel: m, gemeente: g };
    });
}

export type GemeenteZoekItem = { naam: string; provincie: string; url: string };

/** Lijst voor de zoekbox: alle gemeenten met provincie. */
export const zoeklijst = cache((): GemeenteZoekItem[] => {
  const o = overzicht();
  if (!o) return [];
  return o.inhoud.per_provincie.flatMap((p) =>
    p.gemeenten.map((g) => ({ naam: g.naam, provincie: p.provincie, url: g.url })),
  );
});

export type Kerncijfers = {
  gemeenten: number;
  regelingen: number;
  gemeentenMetSubsidie: number;
  bijgewerkt: string;
};

/** Cijfers voor de homepage, berekend uit de gemeentepagina's. */
export const kerncijfers = cache((): Kerncijfers => {
  const m = manifest();
  const gemeenteSlugs = slugs("gemeente");
  let metSubsidie = 0;
  const ids = new Set<number>();
  for (const s of gemeenteSlugs) {
    const g = gemeente(s);
    if (!g) continue;
    if (g.inhoud.maatregelen.some((x) => x.status === "gemeentesubsidie")) metSubsidie++;
    for (const r of g.inhoud.provinciaal) ids.add(r.id);
  }
  for (const p of m.paginas) {
    if (p.paginatype !== "subcategorie") continue;
    const [ms, gs] = p.url.split("/").filter(Boolean);
    const sub = subcategorie(ms, gs);
    sub?.inhoud.gemeentelijk.forEach((r) => ids.add(r.id));
  }
  return {
    gemeenten: gemeenteSlugs.length,
    regelingen: ids.size,
    gemeentenMetSubsidie: metSubsidie,
    bijgewerkt: m.gemaakt_op,
  };
});

export type Voorbeeld = {
  regeling: import("./types").Regeling;
  gemeente: string;
  maatregel: string;
  url: string;
};

/** Eén echte regeling voor het voorbeeld op de homepage: met bedrag en letterlijke bronzin. */
export const voorbeeldRegeling = cache((): Voorbeeld | null => {
  const kandidaten = [["isolatie", "amersfoort"], ...subcategorieParams().map((p) => [p.maatregel, p.gemeente])];
  for (const [m, g] of kandidaten) {
    const p = subcategorie(m, g);
    const r = p?.inhoud.gemeentelijk.find(
      (x) => x.bedrag_tekst && (x.citaten?.maximum || x.citaten?.bedrag) && x.voorwaarden.length >= 2,
    );
    if (p && r) {
      return { regeling: r, gemeente: p.inhoud.gemeente, maatregel: p.inhoud.maatregel.naam, url: p.url };
    }
  }
  return null;
});
