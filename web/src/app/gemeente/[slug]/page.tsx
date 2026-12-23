import Link from "next/link";
import { notFound } from "next/navigation";
import { Icoon } from "@/components/Icoon";
import { Kruimelpad } from "@/components/Kruimelpad";
import { Linklijst } from "@/components/Linklijst";
import { RegelingKaart } from "@/components/RegelingKaart";
import { PaginaStatus } from "@/components/Status";
import { gemeente, slugs } from "@/lib/data";
import { heel, uniek } from "@/lib/format";
import { metaVan } from "@/lib/meta";

export const dynamicParams = false;

export function generateStaticParams() {
  return slugs("gemeente").map((slug) => ({ slug }));
}

export async function generateMetadata(props: PageProps<"/gemeente/[slug]">) {
  const { slug } = await props.params;
  const p = gemeente(slug);
  return p ? metaVan(p) : {};
}

export default async function GemeentePage(props: PageProps<"/gemeente/[slug]">) {
  const { slug } = await props.params;
  const p = gemeente(slug);
  if (!p) notFound();
  const i = p.inhoud;

  return (
    <>
      <div className="kop-band">
        <div className="breed kop-band-binnen">
          <Kruimelpad items={p.breadcrumbs} />
          <header className="pagina-kop">
            <p className="bovenkop">Provincie {i.provincie}</p>
            <h1>Subsidies voor uw woning in {i.gemeente}</h1>
            <p className="inleiding">
              Een overzicht per maatregel. Klik door voor de bedragen, de voorwaarden en de link naar de
              officiële regeling.
            </p>
            {p.laatst_gecontroleerd_tekst && <p className="gecontroleerd">{p.laatst_gecontroleerd_tekst}</p>}
          </header>
        </div>
      </div>
      <div className="breed pagina">

      <section className="sectie">
        <h2>Per maatregel</h2>
        <ul className="maatregel-rijen">
          {i.maatregelen.map((m) => (
            <li key={m.slug}>
              <Link href={m.url} className="maatregel-rij">
                <span className="rij-naam">{m.naam}</span>
                {m.status !== "onbekend" ? (
                  <PaginaStatus status={m.status} tekst={m.status_tekst} />
                ) : (
                  <span />
                )}
                <span className="rij-bedragen">
                  {m.bedragen.length ? heel(uniek(m.bedragen).slice(0, 3).join(" · ")) : "–"}
                </span>
                <Icoon naam="pijl" />
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {i.provinciaal.length > 0 && (
        <section className="sectie">
          <h2>Regelingen van de provincie {i.provincie}</h2>
          <p>Deze regelingen gelden ook voor inwoners van {i.gemeente}.</p>
          {i.provinciaal.map((r) => (
            <RegelingKaart key={r.id} r={r} />
          ))}
        </section>
      )}

      <div className="twee-blokken">
        <Linklijst titel="Buurgemeenten" links={p.interne_links.buurgemeenten} />
        <nav className="linkblok" aria-label="Provincie">
          <h2>Provincie</h2>
          <ul className="links">
            <li>
              <Link href={p.interne_links.provincie.url}>
                Alle subsidies in {p.interne_links.provincie.naam}
              </Link>
            </li>
          </ul>
        </nav>
      </div>
      </div>
    </>
  );
}
