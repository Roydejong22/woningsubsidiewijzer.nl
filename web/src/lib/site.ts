/** Instellingen van de site. Pas aan via omgevingsvariabelen (zie .env.example). */
export const SITE = {
  naam: process.env.NEXT_PUBLIC_SITE_NAME ?? "Woningsubsidiewijzer",
  url: (process.env.NEXT_PUBLIC_SITE_URL ?? "https://woningsubsidiewijzer.nl").replace(/\/$/, ""),
  omschrijving:
    "Alle subsidies voor het verduurzamen van uw koopwoning, per gemeente. Met bedragen en voorwaarden uit de officiële regelingen, en een link naar de bron.",
};

export function absoluut(url: string): string {
  return `${SITE.url}${url}`;
}
