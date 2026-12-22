import type { Regeling } from "@/lib/types";
import { DOELGROEP, NIVEAU, datumTekst, euro, heel, kortTitel } from "@/lib/format";
import { Bronzin } from "./Bronzin";
import { Icoon } from "./Icoon";
import { RegelingStatus } from "./Status";

const CITAAT_LABEL: Record<string, string> = {
  bedrag: "Bedrag",
  maximum: "Maximum",
  startdatum: "Startdatum",
  deadline: "Deadline",
  subsidieplafond: "Budget",
  stapelen: "Combineren",
};

const STAPELEN: Record<string, string> = {
  ja: "Ja, volgens de regeling",
  nee: "Nee, volgens de regeling",
};

/** De zin waar het bedrag vandaan komt: die tonen we altijd, de rest staat ingeklapt. */
function hoofdcitaat(r: Regeling): [string, string] | null {
  for (const k of ["maximum", "bedrag"]) {
    if (r.citaten?.[k]) return [k, r.citaten[k]];
  }
  return null;
}

/**
 * Eén regeling. Alles wat hier staat komt letterlijk uit de bron;
 * de citaten staan erbij, zodat de bezoeker het zelf kan nagaan.
 */
export function RegelingKaart({ r }: { r: Regeling }) {
  const hoofd = hoofdcitaat(r);
  const overige = Object.entries(r.citaten ?? {}).filter(([k, v]) => v && k !== hoofd?.[0]);
  const titel = kortTitel(r.titel);
  const feiten: [string, React.ReactNode][] = [];
  if (r.startdatum) feiten.push(["Aanvragen vanaf", datumTekst(r.startdatum)]);
  if (r.deadline) feiten.push(["Aanvragen tot en met", datumTekst(r.deadline)]);
  if (r.subsidieplafond) feiten.push(["Totaal budget", euro(r.subsidieplafond)]);
  if (r.stapelen in STAPELEN) feiten.push(["Combineren met andere subsidies", STAPELEN[r.stapelen]]);
  if (r.doelgroep.length)
    feiten.push(["Voor wie", r.doelgroep.map((d) => DOELGROEP[d] ?? d).join(", ")]);

  return (
    <article className="regeling">
      <header>
        <div className="labels">
          <span className="niveau">{NIVEAU[r.niveau] ?? r.niveau}</span>
          <RegelingStatus status={r.status} />
          {r.bedrag_type === "lening" && <span className="label-lening">Lening</span>}
        </div>
        <h3 className="regeling-titel" title={titel !== r.titel ? r.titel : undefined}>
          {titel}
        </h3>
        <p className="regeling-bedrag">
          {r.bedrag_tekst ? heel(r.bedrag_tekst) : <span className="onbekend">Bedrag niet in de regeling gevonden</span>}
        </p>
        {hoofd && <Bronzin tekst={hoofd[1]} bron={r.cvdr_id} />}
      </header>

      {feiten.length > 0 && (
        <dl className="feiten">
          {feiten.map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      )}

      {r.voorwaarden.length > 0 && (
        <>
          <h4 className="klein-kop">Belangrijkste voorwaarden</h4>
          <ul className="voorwaarden">
            {r.voorwaarden.map((v) => (
              <li key={v}>{v}</li>
            ))}
          </ul>
        </>
      )}

      {overige.length > 0 && (
        <details className="citaten">
          <summary>Meer uit de regeling</summary>
          {overige.map(([k, v]) => (
            <Bronzin key={k} label={CITAAT_LABEL[k] ?? k} tekst={v} />
          ))}
        </details>
      )}

      <footer className="regeling-voet">
        <a href={r.bron_url} rel="noopener" target="_blank" className="bronlink">
          Officiële regeling
          <Icoon naam="extern" grootte={14} />
        </a>
        {r.laatst_gecontroleerd && (
          <span className="meta">Gecontroleerd {datumTekst(r.laatst_gecontroleerd)}</span>
        )}
      </footer>
    </article>
  );
}
