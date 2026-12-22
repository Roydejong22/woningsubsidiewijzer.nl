import type { Landelijk } from "@/lib/types";
import { datumTekst, euro } from "@/lib/format";
import { Bronzin } from "./Bronzin";
import { Icoon } from "./Icoon";
import { RegelingStatus } from "./Status";

function tariefTekst(bedrag: number, eenheid: string | null | undefined): string {
  if (eenheid === "m2") return `${euro(bedrag)} per m²`;
  if (eenheid) return `${euro(bedrag)} per ${eenheid}`;
  return euro(bedrag);
}

function Bronregel({ l }: { l: Landelijk }) {
  return (
    <footer className="regeling-voet">
      <a href={l.bron_url} rel="noopener" target="_blank" className="bronlink">
        Regeling op rvo.nl
        <Icoon naam="extern" grootte={14} />
      </a>
      <span className="meta">Gecontroleerd {datumTekst(l.gecontroleerd_op)}</span>
    </footer>
  );
}

/** De landelijke regeling (ISDE) met tarieven uit rvo.nl. */
export function LandelijkBlok({ l }: { l: Landelijk }) {
  if (!l.beschikbaar) {
    return (
      <section className="regeling gedempt">
        <h3 className="regeling-titel">{l.titel}</h3>
        {l.toelichting && <p>{l.toelichting}</p>}
        <Bronregel l={l} />
      </section>
    );
  }

  const tarieven = l.tarieven ?? [];
  return (
    <section className="regeling">
      <div className="labels">
        <span className="niveau">Landelijk</span>
        {l.status && <RegelingStatus status={l.status} />}
      </div>
      <h3 className="regeling-titel">{l.titel}</h3>
      {l.toelichting && <p className="melding">{l.toelichting}</p>}

      {tarieven.length > 0 && (
        <div className="tabel-wrap">
          <table className="tabel">
            <caption>
              Bedragen{l.bedragen_vanaf ? ` vanaf ${datumTekst(l.bedragen_vanaf)}` : ""}
            </caption>
            <thead>
              <tr>
                <th scope="col">Maatregel</th>
                <th scope="col" className="getal">
                  Subsidie
                </th>
                <th scope="col" className="getal">
                  Maximaal
                </th>
              </tr>
            </thead>
            <tbody>
              {tarieven.map((t) => (
                <tr key={t.omschrijving}>
                  <th scope="row">{t.omschrijving}</th>
                  <td className="getal">{tariefTekst(t.bedrag, t.eenheid)}</td>
                  <td className="getal">
                    {t.maximum ? euro(t.maximum) : "–"}
                    {t.min_m2 && t.max_m2 ? (
                      <span className="meta blok-meta">
                        {t.min_m2}–{t.max_m2} m²
                      </span>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {l.voorwaarden && l.voorwaarden.length > 0 && (
        <>
          <h4 className="klein-kop">Voorwaarden</h4>
          <ul className="voorwaarden">
            {l.voorwaarden.map((v) => (
              <li key={v}>{v}</li>
            ))}
          </ul>
        </>
      )}

      {tarieven.some((t) => t.citaat) && (
        <details className="citaten">
          <summary>Zo staat het op rvo.nl</summary>
          {tarieven.map((t) => (
            <Bronzin key={t.omschrijving} label={t.omschrijving} tekst={t.citaat} />
          ))}
        </details>
      )}

      <Bronregel l={l} />
    </section>
  );
}
