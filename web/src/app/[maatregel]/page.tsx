import Link from "next/link";
import { notFound } from "next/navigation";
import { GemeenteZoeker } from "@/components/GemeenteZoeker";
import { Kruimelpad } from "@/components/Kruimelpad";
import { LandelijkBlok } from "@/components/LandelijkBlok";
import { MAATREGELEN, maatregel as leesMaatregel, zoeklijst } from "@/lib/data";
import { heel, uniek } from "@/lib/format";
import { metaVan } from "@/lib/meta";

export const dynamicParams = false;

export function generateStaticParams() {
  return MAATREGELEN.map((m) => ({ maatregel: m.slug }));
}

export async function generateMetadata(props: PageProps<"/[maatregel]">) {
  const { maatregel } = await props.params;
  const p = leesMaatregel(maatregel);
  return p ? metaVan(p) : {};
}

export default async function MaatregelPage(props: PageProps<"/[maatregel]">) {
  const { maatregel } = await props.params;
  const p = leesMaatregel(maatregel);
  if (!p) notFound();
  const i = p.inhoud;
  const naamKlein = i.maatregel.naam.toLowerCase();

  return (
    <>
      <div className="kop-band">
        <div className="breed kop-band-binnen">
          <Kruimelpad items={p.breadcrumbs} />
          <header className="pagina-kop">
            <h1>Subsidie voor {naamKlein} per gemeente</h1>
            <p className="inleiding">
              In {i.aantal_gemeenten.toLocaleString("nl-NL")} van de{" "}
              {i.gemeenten_totaal.toLocaleString("nl-NL")} gemeenten vonden we een gemeentelijke of
              provinciale regeling voor {naamKlein}.
            </p>
            <GemeenteZoeker
              gemeenten={zoeklijst()}
              maatregel={i.maatregel.slug}
              label={`Zoek uw gemeente voor ${naamKlein}`}
            />
          </header>
        </div>
      </div>
      <div className="breed pagina">

      <section className="sectie">
        <h2>Landelijke subsidie</h2>
        {i.landelijk ? (
          <LandelijkBlok l={i.landelijk} />
        ) : (
          <p className="leeg">
            {i.geen_landelijke_regeling ?? `Er is geen landelijke subsidie voor ${naamKlein}.`}
          </p>
        )}
      </section>

      <section className="sectie">
        <h2>Gemeenten met een regeling voor {naamKlein}</h2>
        {i.per_provincie.map((prov) => (
          <div key={prov.url} className="provincie-groep">
            <h3>
              <Link href={prov.url}>{prov.provincie}</Link>{" "}
              <span className="sub">({prov.gemeenten.length})</span>
            </h3>
            <ul className="gemeente-bedragen">
              {prov.gemeenten.map((g) => (
                <li key={g.url}>
                  <Link href={g.url}>{g.naam}</Link>
                  <span className="sub">{heel(uniek(g.bedragen).slice(0, 3).join(" · "))}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
        <p>
          Staat uw gemeente er niet bij? Gebruik de zoekbox hierboven of bekijk{" "}
          <Link href="/gemeente/">alle gemeenten</Link>.
        </p>
      </section>

      <nav className="linkblok" aria-label="Andere maatregelen">
        <h2>Andere maatregelen</h2>
        <ul className="links">
          {p.interne_links.andere_maatregelen.map((l) => (
            <li key={l.url}>
              <Link href={l.url}>{l.naam}</Link>
            </li>
          ))}
        </ul>
      </nav>
      </div>
    </>
  );
}
