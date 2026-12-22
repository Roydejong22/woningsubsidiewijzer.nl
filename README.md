# Subsidie-scraper

Haalt voor alle Nederlandse gemeenten de subsidieregelingen voor woningverduurzaming op en maakt per pagina een JSON-bestand voor een site-generator.

## Installeren

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env      # vul minimaal CONTACT_EMAIL en BASE_URL in
```

### AI-extractie zonder API-key

De extractie loopt via Claude Code, met je gewone Claude-inlog (Pro of Max). Een API-key is niet nodig.

1. Installeer Claude Code (https://claude.com/claude-code) en start één keer `claude` om in te loggen.
2. Klaar. `subsidie-scraper extract` roept zelf `claude -p` aan, zonder gereedschap en in een lege map: het model kan alleen de tekst lezen en antwoorden.

Instellingen in `.env`: `CLAUDE_CODE_MODEL` (standaard `sonnet`) en `CLAUDE_CODE_EFFORT` (standaard `medium`).

Dit telt mee voor de gebruikslimiet van je abonnement. Bij de limiet stopt `extract` netjes. Alles wat al klaar is, blijft bewaard: draai `extract` later opnieuw om verder te gaan. Regelingen met een maatregel en "subsidie" in de titel gaan eerst.

Liever de API? Zet `LLM_BACKEND=api`, installeer `pip install -e ".[api]"` en log in met `ant auth login` of zet `ANTHROPIC_API_KEY`.

## Gebruiken

```powershell
subsidie-scraper sync-gemeenten              # gemeenten, aliassen, buurgemeenten
subsidie-scraper scrape --provincie utrecht  # of --gemeente {slug} of --all
subsidie-scraper extract --schatting         # hoeveel werk er nog ligt
subsidie-scraper extract --limiet 20         # daarna zonder limiet
subsidie-scraper review                      # wat moet een mens nakijken?
subsidie-scraper review --id 12              # alle velden en citaten van één item
subsidie-scraper review --id 12 --goedkeuren
subsidie-scraper review --id 12 --afwijzen
subsidie-scraper review --id 12 --corrigeer maximum=1500 --corrigeer deadline=2027-12-31
subsidie-scraper export
subsidie-scraper report
```

Een afgebroken `scrape` gaat bij hetzelfde commando verder waar hij was. Met `--opnieuw` begint hij vooraan. Logs staan in `data/scraper.log`.

Tests: `pytest`.

## Bronnen (gecontroleerd op 20 december 2026)

| Gegevens | Bron |
|---|---|
| Gemeenten en provincies | CBS OData v4, tabel "Gebieden in Nederland {jaar}" |
| Grenzen, buren, herindelingen sinds 2016 | PDOK, CBS gebiedsindelingen (OGC API) |
| Gemeentelijke en provinciale regelingen | CVDR via SRU, `zoekservice.overheid.nl/sru/Search` |
| Plafonds en openstellingen | CVDR-plafondbesluiten en Gemeenteblad via SRU, `repository.overheid.nl/sru` |
| ISDE | `config/landelijk.json`, met de hand bijgehouden |

### robots.txt en de SRU-API's

De `robots.txt` van beide SRU-domeinen zegt `Disallow: /`. Overheid.nl documenteert deze API's tegelijk als koppeling voor hergebruik door ontwikkelaars, met een fair-use-beleid ([Handleiding SRU 2.0](https://data.overheid.nl/sites/default/files/dataset/50aecb9c-75b0-41d9-ae38-dedfad4ad507/resources/HandleidingSRU2.0.pdf)). Daarom zijn precies die twee paden uitgezonderd. Voor al het andere geldt robots.txt gewoon. Met `SRU_API_TOESTAAN=false` zet u de uitzondering uit; dan werkt het scrapen van regelingen niet.

## Hoe de betrouwbaarheid is geregeld

- Elk bedrag en elke datum heeft een citaat. Code controleert of dat citaat letterlijk in de bron staat én of het bedrag of de datum erin voorkomt. Zo niet, dan wordt het veld leeg en gaat het item naar review.
- Getallen in de voorwaarden moeten ook in de bron staan.
- Items in review tellen niet mee en staan zonder bedragen in `in_controle`.
- "Geen gemeentesubsidie" verschijnt alleen als de gemeente volledig is opgehaald en uitgelezen. Anders is de status `onbekend` en `index: false`.
- `open` vraagt een bewezen deadline in de toekomst. Een geldige regeling zonder deadline krijgt status `onbekend`: wij weten dan niet of er nog budget is.
- De stapelberekening verschijnt alleen als alle bedragen bekend zijn, alles open is en de regeling combineren uitdrukkelijk toestaat.
- Informatie uit plafondbesluiten gaat altijd langs review, omdat de koppeling aan een regeling een inschatting is.

## ISDE bijhouden

`config/landelijk.json` bevat per regeling versies met een begin- en einddatum. Bij elke `scrape` controleert het programma of de citaten nog op rvo.nl staan en of `gecontroleerd_op` niet ouder is dan 90 dagen. Klopt dat niet, dan gaat de regeling naar review en **verdwijnen de ISDE-bedragen van alle pagina's** tot u het bestand bijwerkt of het item goedkeurt.

Vul bij een wijziging altijd het bedrag, het letterlijke citaat en `gecontroleerd_op` in. Een bedrag dat niet in zijn citaat staat, wordt bij het laden geweigerd.

## Export

```
export/
  gemeente-overzicht/index.json      /gemeente/
  maatregel/{maatregel}.json         /{maatregel}/
  provincie/{slug}.json              /provincie/{slug}/
  gemeente/{slug}.json               /gemeente/{slug}/
  subcategorie/{maatregel}/{slug}.json   /{maatregel}/{slug}/
  pages_manifest.json, sitemap.xml, redirects.json
```

`laatst_gewijzigd` verandert alleen als de inhoud verandert, niet als een pagina alleen opnieuw is gecontroleerd.

Status per maatregel: `gemeentesubsidie`, `alleen_provinciaal`, `alleen_landelijk`, `geen_regeling` (bijvoorbeeld een thuisbatterij, waarvoor geen ISDE bestaat) of `onbekend`.

## Afwijkingen van de opdracht

- Bedragen staan in de extractie per maatregel, omdat één regeling vaak verschillende tarieven heeft.
- Er is een extra tabel `brondocumenten` met de opgehaalde tekst. Zo staan scrapen en extractie los van elkaar.
- Er zijn extra velden, zoals `stapelen`, `budget_op`, `startdatum` en `review_reden`.
- Subcategoriebestanden staan in een map per maatregel, anders zouden ze elkaar overschrijven.

## Bekende beperkingen

- Een regeling die alleen op de website van een gemeente staat en niet in CVDR, wordt niet gevonden. Dat geldt ook voor de melding dat een budget op is.
- Na een herindeling kunnen regels van de oude gemeente nog een tijd gelden. Die worden niet onder de oude naam gezocht.
- Redirects gaan terug tot herindelingen vanaf 2016. Oudere namen kunt u toevoegen in `config/gemeente_overrides.json`.
- Is een gemeente gesplitst, dan wijst de redirect naar het grootste deel (`gesplitst: true`).

## Database wijzigen

Migraties draaien vanzelf bij elk commando. Een nieuwe migratie maakt u na een wijziging in `db/models.py`:

```powershell
alembic revision --autogenerate -m "omschrijving"
```

Voor Postgres: installeer `psycopg` en zet `DATABASE_URL=postgresql+psycopg://...`.
