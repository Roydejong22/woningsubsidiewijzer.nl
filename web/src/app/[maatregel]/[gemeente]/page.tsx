import Link from "next/link";
import { notFound } from "next/navigation";
import { Kruimelpad } from "@/components/Kruimelpad";
import { LandelijkBlok } from "@/components/LandelijkBlok";
import { Linklijst } from "@/components/Linklijst";
import { RegelingKaart } from "@/components/RegelingKaart";
import { PaginaStatus } from "@/components/Status";
import { subcategorie, subcategorieParams } from "@/lib/data";
import { metaVan } from "@/lib/meta";

export const dynamicParams = false;

export function generateStaticParams() {
  return subcategorieParams();
}

export async function generateMetadata(props: PageProps<"/[maatregel]/[gemeente]">) {
  const { maatregel, gemeente } = await props.params;
  const p = subcategorie(maatregel, gemeente);
  return p ? metaVan(p) : {};
}

export default async function SubcategoriePage(props: PageProps<"/[maatregel]/[gemeente]">) {
  const { maatregel, gemeente } = await props.params;
  const p = subcategorie(maatregel, gemeente);
  if (!p) notFound();
  const i = p.inhoud;
  const links = p.interne_links;
  const naamKlein = i.maatregel.naam.toLowerCase();
  const heeftLokaal = i.gemeentelijk.length + i.provinciaal.length > 0;
  // Documenten die nog gecontroleerd moeten worden, tonen we niet.
  const ongecontroleerd = new Set(i.in_controle.map((d) => d.bron_url));
  const bronnen = i.bronnen.filter((b) => !ongecontroleerd.has(b.url));

  return (
    <>
      <div className="kop-band">
        <div className="breed kop-band-binnen">
          <Kruimelpad items={p.breadcrumbs} />
          <header className="pagina-kop">
            <p className="bovenkop">
              {i.maatregel.naam} · gemeente {i.gemeente} · provincie {i.provincie}
            </p>
            <h1>
              Subsidie voor {naamKlein} in {i.gemeente}
            </h1>
            {i.status !== "onbekend" && (
              <div className="samenvatting">
                <PaginaStatus status={i.status} tekst={i.status_tekst} />
                <p>{i.uitleg}</p>
              </div>
            )}
            {p.laatst_gecontroleerd_tekst && <p className="gecontroleerd">{p.laatst_gecontroleerd_tekst}</p>}
          </header>
        </div>
      </div>
      <div className="breed pagina">

      <div className="twee-delen">
        <div className="hoofd">
          {i.gemeentelijk.length > 0 && (
            <section className="sectie">
              <h2>Regelingen van de gemeente {i.gemeente}</h2>
              {i.gemeentelijk.map((r) => (
                <RegelingKaart key={r.id} r={r} />
              ))}
            </section>
          )}

          {i.provinciaal.length > 0 && (
            <section className="sectie">
              <h2>Regelingen van de provincie {i.provincie}</h2>
              {i.provinciaal.map((r) => (
                <RegelingKaart key={r.id} r={r} />
              ))}
            </section>
          )}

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

          {!heeftLokaal && i.dichtstbijzijnde_met_subsidie.length > 0 && (
            <section className="sectie">
              <h2>Gemeenten in de buurt met een regeling</h2>
              <p>
                {i.gemeente} heeft voor zover wij weten geen eigen regeling voor {naamKlein}. Deze
                gemeenten in de buurt wel:
              </p>
              <ul className="afstanden">
                {i.dichtstbijzijnde_met_subsidie.map((g) => (
                  <li key={g.url}>
                    <Link href={g.url}>{g.naam}</Link>
                    <span className="sub">{g.afstand_km.toLocaleString("nl-NL")} km</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {i.niet_open.length > 0 && (
            <section className="sectie">
              <details className="ingeklapt">
                <summary>
                  <h2>Gesloten en verlopen regelingen ({i.niet_open.length})</h2>
                </summary>
                <p>Deze regelingen staan er voor de volledigheid. Aanvragen kan niet meer.</p>
                {i.niet_open.map((r) => (
                  <RegelingKaart key={r.id} r={r} />
                ))}
              </details>
            </section>
          )}

          {bronnen.length > 0 && (
            <section className="sectie">
              <h2>Bronnen</h2>
              <ul className="bronlijst">
                {bronnen.map((b) => (
                  <li key={b.url}>
                    <a href={b.url} rel="noopener" target="_blank">
                      {b.titel}
                    </a>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <p className="disclaimer">
            Wij doen ons best om alles juist en actueel te houden, maar de officiële regeling is
            leidend. Kijk daar altijd voordat u een aanvraag doet of een offerte tekent.
          </p>
        </div>

        <aside className="zijkant">
          <nav aria-label={`Andere maatregelen in ${i.gemeente}`} className="zijblok">
            <h2>Meer in {i.gemeente}</h2>
            <ul>
              <li>
                <Link href={links.gemeente.url}>Alle subsidies in {i.gemeente}</Link>
              </li>
              {links.andere_maatregelen.map((l) => (
                <li key={l.url}>
                  <Link href={l.url}>{l.naam}</Link>
                </li>
              ))}
            </ul>
          </nav>
          <Linklijst titel={`${i.maatregel.naam} in de buurt`} links={links.buurgemeenten} />
          <nav className="zijblok" aria-label="Provincie">
            <h2>Provincie</h2>
            <ul>
              <li>
                <Link href={links.provincie.url}>Subsidies in {links.provincie.naam}</Link>
              </li>
              <li>
                <Link href={`/${i.maatregel.slug}/`}>{i.maatregel.naam} in heel Nederland</Link>
              </li>
            </ul>
          </nav>
        </aside>
      </div>
      </div>
    </>
  );
}
