# Subsidiedirectory (Next.js)

De website bij de scraper. Alle pagina's worden bij de build gemaakt uit de JSON-export in
`../export` (gemaakt met `subsidie-scraper export`). Er is geen database of API nodig.

## Starten

```powershell
cd scrapt\web
npm install          # eenmalig
npm run build        # maakt alle ±2.400 pagina's (ongeveer 1 minuut)
npm start            # http://localhost:3000
```

Tijdens het ontwikkelen: `npm run dev`.

Na een nieuwe scraperronde: eerst `subsidie-scraper export`, dan opnieuw `npm run build`.

## Instellingen

Kopieer `.env.example` naar `.env.local` en vul in:

| Variabele | Betekenis |
|---|---|
| `NEXT_PUBLIC_SITE_NAME` | Naam van de site (titels, logo) |
| `NEXT_PUBLIC_SITE_URL` | Echte domeinnaam, voor canonical-URL's en de sitemap |
| `DATA_DIR` | Andere map met de export (standaard `../export`) |

## Sitestructuur

| URL | Pagina | Aantal |
|---|---|---|
| `/` | Home: zoekbox, maatregelen, provincies | 1 |
| `/{maatregel}/` | Maatregel landelijk: ISDE-tarieven en gemeenten met subsidie | 6 |
| `/{maatregel}/{gemeente}/` | Subsidie voor één maatregel in één gemeente | 2.052 |
| `/gemeente/` | Alle gemeenten per provincie | 1 |
| `/gemeente/{gemeente}/` | Alle maatregelen in één gemeente | 342 |
| `/provincie/{provincie}/` | Provinciale regelingen en overzicht per gemeente | 12 |
| `/werkwijze/` | Bronnen en hoe de gegevens worden gecontroleerd | 1 |

Maatregelen: `isolatie`, `zonnepanelen`, `kozijnen-glas`, `thuisbatterij`, `warmtepomp`, `monument`.

## SEO

- Titels, beschrijvingen en kruimelpaden komen uit de export.
- Pagina's met alleen landelijke informatie krijgen `noindex, follow` en staan niet in de sitemap.
- `sitemap.xml` en `robots.txt` worden automatisch gemaakt.
- Heringedeelde gemeenten krijgen een 301-redirect (uit `export/redirects.json`).
- Kruimelpaden hebben BreadcrumbList-structured data.

## Hosting

Werkt op elke host die Next.js draait (bijvoorbeeld Vercel of een eigen server met `npm start`).
Zorg dat de map `export` bij de build beschikbaar is, of zet `DATA_DIR`.
