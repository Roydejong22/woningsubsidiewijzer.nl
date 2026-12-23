import Link from "next/link";
import { notFound } from "next/navigation";
import { GemeenteZoeker } from "@/components/GemeenteZoeker";
import { Kruimelpad } from "@/components/Kruimelpad";
import { overzicht, zoeklijst } from "@/lib/data";
import { metaVan } from "@/lib/meta";

export function generateMetadata() {
  const p = overzicht();
  return p ? metaVan(p) : {};
}

export default function GemeentenPage() {
  const p = overzicht();
  if (!p) notFound();

  return (
    <>
      <div className="kop-band">
        <div className="breed kop-band-binnen">
          <Kruimelpad items={p.breadcrumbs} />
          <header className="pagina-kop">
            <h1>Alle gemeenten</h1>
            <p className="inleiding">Kies uw gemeente voor een overzicht van alle subsidies voor uw woning.</p>
            <GemeenteZoeker gemeenten={zoeklijst()} />
          </header>
        </div>
      </div>
      <div className="breed pagina">

      <nav aria-label="Provincies" className="spring">
        {p.inhoud.per_provincie.map((prov) => (
          <a key={prov.url} href={`#${prov.url.split("/").filter(Boolean).at(-1)}`}>
            {prov.provincie}
          </a>
        ))}
      </nav>

      {p.inhoud.per_provincie.map((prov) => (
        <section key={prov.url} className="sectie" id={prov.url.split("/").filter(Boolean).at(-1)}>
          <h2>
            <Link href={prov.url}>{prov.provincie}</Link>
          </h2>
          <ul className="links kolommen">
            {prov.gemeenten.map((g) => (
              <li key={g.url}>
                <Link href={g.url}>{g.naam}</Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
      </div>
    </>
  );
}
