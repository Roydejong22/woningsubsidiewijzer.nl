import Link from "next/link";
import { notFound } from "next/navigation";
import { Icoon } from "@/components/Icoon";
import { Kruimelpad } from "@/components/Kruimelpad";
import { RegelingKaart } from "@/components/RegelingKaart";
import { MAATREGELEN, provincie, slugs } from "@/lib/data";
import { metaVan } from "@/lib/meta";

export const dynamicParams = false;

export function generateStaticParams() {
  return slugs("provincie").map((slug) => ({ slug }));
}

export async function generateMetadata(props: PageProps<"/provincie/[slug]">) {
  const { slug } = await props.params;
  const p = provincie(slug);
  return p ? metaVan(p) : {};
}

export default async function ProvinciePage(props: PageProps<"/provincie/[slug]">) {
  const { slug } = await props.params;
  const p = provincie(slug);
  if (!p) notFound();
  const i = p.inhoud;

  return (
    <>
      <div className="kop-band">
        <div className="breed kop-band-binnen">
          <Kruimelpad items={p.breadcrumbs} />
          <header className="pagina-kop">
            <h1>Subsidies voor uw woning in de provincie {i.provincie}</h1>
            <p className="inleiding">
              Regelingen van de provincie zelf, en per gemeente voor welke maatregelen er een eigen
              subsidie is.
            </p>
          </header>
        </div>
      </div>
      <div className="breed pagina">

      <section className="sectie">
        <h2>Gemeenten in {i.provincie}</h2>
        <ul className="matrix-lijst">
          {i.gemeenten.map((g) => {
            const gslug = g.url.split("/").filter(Boolean).at(-1);
            const met = MAATREGELEN.filter((m) => g.maatregelen_met_subsidie.includes(m.slug));
            return (
              <li key={g.url}>
                <Link href={g.url} className="matrix-gemeente">
                  {g.naam}
                </Link>
                {met.length ? (
                  <ul className="chips">
                    {met.map((m) => (
                      <li key={m.slug}>
                        <Link href={`/${m.slug}/${gslug}/`}>{m.naam}</Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="meta">Geen eigen regeling gevonden</p>
                )}
              </li>
            );
          })}
        </ul>
        <div className="tabel-wrap matrix-wrap">
          <table className="tabel matrix">
            <caption>Een vinkje betekent dat we voor deze gemeente een regeling voor die maatregel vonden</caption>
            <thead>
              <tr>
                <th scope="col">Gemeente</th>
                {MAATREGELEN.map((m) => (
                  <th key={m.slug} scope="col">
                    {m.naam}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {i.gemeenten.map((g) => {
                const gslug = g.url.split("/").filter(Boolean).at(-1);
                return (
                  <tr key={g.url}>
                    <th scope="row">
                      <Link href={g.url}>{g.naam}</Link>
                    </th>
                    {MAATREGELEN.map((m) =>
                      g.maatregelen_met_subsidie.includes(m.slug) ? (
                        <td key={m.slug}>
                          <Link
                            href={`/${m.slug}/${gslug}/`}
                            className="vink"
                            aria-label={`${m.naam} in ${g.naam}: regeling gevonden`}
                          >
                            <Icoon naam="vink" />
                          </Link>
                        </td>
                      ) : (
                        <td key={m.slug} className="geen">
                          <span className="sr-only">geen regeling gevonden</span>
                          <span aria-hidden="true">–</span>
                        </td>
                      ),
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="sectie">
        <h2>Regelingen van de provincie {i.provincie}</h2>
        {i.provinciaal.length ? (
          i.provinciaal.map((r) => <RegelingKaart key={r.id} r={r} />)
        ) : (
          <p className="leeg">
            We vonden geen provinciale regeling voor particuliere woningeigenaren in {i.provincie}.
          </p>
        )}
      </section>
      </div>
    </>
  );
}
