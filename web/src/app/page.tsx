import Link from "next/link";
import { Bronzin } from "@/components/Bronzin";
import { GemeenteZoeker } from "@/components/GemeenteZoeker";
import { Icoon } from "@/components/Icoon";
import { RegelingStatus } from "@/components/Status";
import {
  MAATREGELEN,
  kerncijfers,
  maatregel,
  overzicht,
  voorbeeldRegeling,
  zoeklijst,
} from "@/lib/data";
import { datumTekst, heel, kortTitel } from "@/lib/format";
import { SITE, absoluut } from "@/lib/site";

/** Een echte regeling uit de data, als voorbeeld van wat elke pagina laat zien. */
function Voorbeeld() {
  const v = voorbeeldRegeling();
  if (!v) return null;
  const r = v.regeling;
  const citaat = r.citaten.maximum ?? r.citaten.bedrag;
  return (
    <aside className="voorbeeld" aria-label={`Voorbeeld: ${v.maatregel.toLowerCase()} in ${v.gemeente}`}>
      <p className="voorbeeld-kop">
        <span>
          {v.maatregel} in {v.gemeente}
        </span>
        <RegelingStatus status={r.status} />
      </p>
      <h2 className="regeling-titel">{kortTitel(r.titel)}</h2>
      <p className="regeling-bedrag">{heel(r.bedrag_tekst ?? "")}</p>
      {citaat && <Bronzin tekst={citaat} bron={r.cvdr_id} />}
      <ul className="voorwaarden">
        {r.voorwaarden.slice(0, 2).map((x) => (
          <li key={x}>{x}</li>
        ))}
      </ul>
      <Link href={v.url} className="voorbeeld-link">
        Alle regelingen voor {v.maatregel.toLowerCase()} in {v.gemeente}
        <Icoon naam="pijl" />
      </Link>
    </aside>
  );
}

export default function Home() {
  const cijfers = kerncijfers();
  const ov = overzicht();
  const maatregelen = MAATREGELEN.map((m) => ({ ...m, pagina: maatregel(m.slug) }));

  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: SITE.naam,
    url: absoluut("/"),
    inLanguage: "nl-NL",
  };

  return (
    <>
      <section className="held">
        <div className="breed held-raster">
          <div className="held-tekst">
            <h1>Subsidie voor uw woning, per gemeente uitgezocht</h1>
            <p className="inleiding">
              Isolatie, zonnepanelen, glas, warmtepompen, thuisbatterijen en monumenten. Met het bedrag
              en de voorwaarden zoals ze in de officiële regeling staan.
            </p>
            <GemeenteZoeker gemeenten={zoeklijst()} />
            <p className="held-meta">
              {cijfers.gemeenten.toLocaleString("nl-NL")} gemeenten ·{" "}
              {cijfers.regelingen.toLocaleString("nl-NL")} regelingen · bijgewerkt{" "}
              {datumTekst(cijfers.bijgewerkt)}
            </p>
          </div>
          <Voorbeeld />
        </div>
      </section>

      <section className="breed blok">
        <h2>Subsidie per maatregel</h2>
        <ul className="maatregelen">
          {maatregelen.map((m) => (
            <li key={m.slug}>
              <Link href={`/${m.slug}/`} className="maatregel-link">
                <span className="maatregel-naam">{m.naam}</span>
                <span className="maatregel-kort">{m.kort}</span>
                {m.pagina && (
                  <span className="meta maatregel-aantal">
                    {m.pagina.inhoud.aantal_gemeenten.toLocaleString("nl-NL")} gemeenten
                  </span>
                )}
                <Icoon naam="pijl" />
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {ov && (
        <section className="breed blok">
          <h2>Per provincie</h2>
          <ul className="provincies">
            {ov.inhoud.per_provincie.map((p) => (
              <li key={p.url}>
                <Link href={p.url}>{p.provincie}</Link>
                <span className="meta">{p.gemeenten.length}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="breed blok werkwijze-blok">
        <h2>Waar de gegevens vandaan komen</h2>
        <dl className="werkwijze-lijst">
          <div>
            <dt>Officiële bronnen</dt>
            <dd>
              Regelingen komen uit de databank met lokale regelgeving van de overheid, uit gemeente- en
              provinciebladen en van rvo.nl.
            </dd>
          </div>
          <div>
            <dt>Letterlijk nagelopen</dt>
            <dd>
              Een bedrag of datum staat hier alleen als die letterlijk in de regeling staat. Anders staat
              er “onbekend”.
            </dd>
          </div>
          <div>
            <dt>Altijd met bron</dt>
            <dd>Bij elke regeling staat de zin waar het bedrag vandaan komt, en een link naar de volledige tekst.</dd>
          </div>
        </dl>
        <p>
          <Link href="/werkwijze/">Meer over de werkwijze</Link>
        </p>
      </section>

      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
    </>
  );
}
