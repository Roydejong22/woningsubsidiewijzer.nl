import type { Metadata } from "next";
import { Nunito_Sans } from "next/font/google";
import Image from "next/image";
import Link from "next/link";
import { Hoofdmenu } from "@/components/Hoofdmenu";
import { MAATREGELEN, manifest } from "@/lib/data";
import { datumTekst } from "@/lib/format";
import { SITE } from "@/lib/site";
import "./globals.css";

// Huisstijl: Nunito Sans voor alles (woningsubsidiewijzer-brand.css).
const sans = Nunito_Sans({ subsets: ["latin"], weight: ["400", "600", "700", "800"], variable: "--font-sans" });

export const metadata: Metadata = {
  metadataBase: new URL(SITE.url),
  title: { default: `${SITE.naam}: subsidie voor uw woning per gemeente`, template: `%s | ${SITE.naam}` },
  description: SITE.omschrijving,
};

const PROVINCIES: [string, string][] = [
  ["drenthe", "Drenthe"],
  ["flevoland", "Flevoland"],
  ["fryslan", "Fryslân"],
  ["gelderland", "Gelderland"],
  ["groningen", "Groningen"],
  ["limburg", "Limburg"],
  ["noord-brabant", "Noord-Brabant"],
  ["noord-holland", "Noord-Holland"],
  ["overijssel", "Overijssel"],
  ["utrecht", "Utrecht"],
  ["zeeland", "Zeeland"],
  ["zuid-holland", "Zuid-Holland"],
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const bijgewerkt = datumTekst(manifest().gemaakt_op);
  return (
    <html lang="nl" className={sans.variable}>
      <body>
        <noscript>
          <style>{`.hoofdmenu ul{display:flex!important;position:static!important;box-shadow:none!important}.menuknop{display:none!important}`}</style>
        </noscript>
        <a className="skiplink" href="#inhoud">
          Naar de inhoud
        </a>
        <header className="site-kop">
          <div className="breed site-kop-binnen">
            <Link href="/" className="logo" aria-label={`${SITE.naam}, naar de homepage`}>
              <Image src="/logo.png" alt="" width={1063} height={240} loading="eager" className="logo-beeld" />
            </Link>
            <Hoofdmenu
              items={MAATREGELEN.map((m) => ({ naam: m.naam, url: `/${m.slug}/` }))}
              extra={{ naam: "Alle gemeenten", url: "/gemeente/" }}
            />
          </div>
        </header>

        <main id="inhoud">{children}</main>

        <footer className="site-voet">
          <div className="breed voet-merk">
            <Link href="/" aria-label={`${SITE.naam}, naar de homepage`}>
              <Image src="/logo.png" alt="" width={1063} height={240} className="logo-beeld" />
            </Link>
          </div>
          <div className="breed voet-raster">
            <section>
              <h2>Maatregelen</h2>
              <ul>
                {MAATREGELEN.map((m) => (
                  <li key={m.slug}>
                    <Link href={`/${m.slug}/`}>Subsidie {m.naam.toLowerCase()}</Link>
                  </li>
                ))}
              </ul>
            </section>
            <section>
              <h2>Provincies</h2>
              <ul className="twee-kolommen">
                {PROVINCIES.map(([slug, naam]) => (
                  <li key={slug}>
                    <Link href={`/provincie/${slug}/`}>{naam}</Link>
                  </li>
                ))}
              </ul>
            </section>
            <section>
              <h2>Over deze site</h2>
              <ul>
                <li>
                  <Link href="/werkwijze/">Werkwijze en bronnen</Link>
                </li>
                <li>
                  <Link href="/gemeente/">Alle gemeenten</Link>
                </li>
              </ul>
              <p className="voet-tekst">
                {SITE.naam} is geen overheidswebsite. Wij verzamelen regelingen uit officiële
                bronnen. Controleer altijd de regeling zelf voordat u iets aanvraagt.
              </p>
              {bijgewerkt && <p className="voet-tekst">Gegevens bijgewerkt op {bijgewerkt}.</p>}
            </section>
          </div>
        </footer>
      </body>
    </html>
  );
}
