const euro0 = new Intl.NumberFormat("nl-NL", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
const euro2 = new Intl.NumberFormat("nl-NL", {
  style: "currency",
  currency: "EUR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const datum = new Intl.DateTimeFormat("nl-NL", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "Europe/Amsterdam",
});

export function euro(bedrag: number): string {
  return Number.isInteger(bedrag) ? euro0.format(bedrag) : euro2.format(bedrag);
}

/** "2027-01-05" -> "5 januari 2027". */
export function datumTekst(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const d = new Date(`${iso.slice(0, 10)}T12:00:00Z`);
  return Number.isNaN(d.getTime()) ? null : datum.format(d);
}

export const DOELGROEP: Record<string, string> = {
  "eigenaar-bewoner": "Eigenaar-bewoners",
  huurder: "Huurders",
  VvE: "VvE's",
  monumenteigenaar: "Monumenteigenaren",
  overig: "Overig",
};

export const NIVEAU: Record<string, string> = {
  gemeente: "Gemeente",
  provincie: "Provincie",
  regio: "Regio",
};

/** Dubbele bedragteksten weghalen, volgorde behouden. */
export function uniek<T>(lijst: T[]): T[] {
  return [...new Set(lijst)];
}

/**
 * Lange besluittitels inkorten tot de citeertitel tussen haakjes, zoals
 * "Besluit van Gedeputeerde Staten ... (Subsidieregeling isolatie koopwoningen)".
 */
export function kortTitel(titel: string): string {
  const m = titel.match(/\(([^()]{8,})\)\s*\.?\s*$/);
  if (m && titel.length > 90 && /^(besluit|regeling|verordening)/i.test(titel)) return m[1].trim();
  return titel;
}

/** "€ 2.000" nooit over twee regels laten breken. */
export function heel(tekst: string): string {
  return tekst.replace(/€ /g, "€\u00a0");
}

export function plural(n: number, een: string, meer: string): string {
  return `${n.toLocaleString("nl-NL")} ${n === 1 ? een : meer}`;
}
