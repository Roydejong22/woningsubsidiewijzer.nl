import type { Metadata } from "next";
import Link from "next/link";
import { Kruimelpad } from "@/components/Kruimelpad";
import { manifest } from "@/lib/data";
import { datumTekst } from "@/lib/format";
import { SITE, absoluut } from "@/lib/site";

export const metadata: Metadata = {
  title: "Werkwijze en bronnen",
  description: `Hoe ${SITE.naam} subsidieregelingen verzamelt en controleert, en welke officiële bronnen we gebruiken.`,
  alternates: { canonical: absoluut("/werkwijze/") },
};

export default function WerkwijzePage() {
  return (
    <>
      <div className="kop-band">
        <div className="smal kop-band-binnen">
          <Kruimelpad
            items={[
              { naam: "Home", url: "/" },
              { naam: "Werkwijze", url: "/werkwijze/" },
            ]}
          />
          <header className="pagina-kop">
          <h1>Werkwijze en bronnen</h1>
          <p className="inleiding">
            {SITE.naam} verzamelt subsidies voor particuliere woningeigenaren uit officiële bronnen. We
            tonen liever “onbekend” dan een bedrag dat we niet zeker weten.
          </p>
          </header>
        </div>
      </div>
      <div className="smal pagina">
      <article className="tekst">

        <h2>Welke bronnen we gebruiken</h2>
        <ul>
          <li>
            <strong>Lokale regelgeving</strong> (lokaleregelgeving.overheid.nl): de verordeningen en
            subsidieregelingen van gemeenten en provincies.
          </li>
          <li>
            <strong>Gemeenteblad en provinciaal blad</strong> (officielebekendmakingen.nl): besluiten
            over budgetten, openstelling en sluiting.
          </li>
          <li>
            <strong>RVO</strong> (rvo.nl): de landelijke ISDE-subsidie voor isolatie, glas en
            warmtepompen.
          </li>
          <li>
            <strong>CBS en PDOK</strong>: de actuele lijst met gemeenten, en welke gemeenten aan elkaar
            grenzen.
          </li>
        </ul>

        <h2>Hoe we een regeling uitlezen</h2>
        <p>
          Een computerprogramma leest de officiële tekst en haalt daar het bedrag, het maximum, de
          voorwaarden en de data uit. Daarna controleert een tweede programma of elk bedrag en elke
          datum <em>letterlijk</em> in de regeling staat. Is dat niet zo, dan tonen we het niet.
          Twijfelt het programma, dan tonen we de regeling pas nadat we die met de hand hebben gecontroleerd.
        </p>
        <p>
          Bij elke regeling ziet u onder “Zo staat het in de regeling” de zinnen waar het bedrag of de
          datum vandaan komt, en een link naar de volledige officiële tekst.
        </p>

        <h2>Wat de statussen betekenen</h2>
        <dl className="begrippen">
          <dt>Open</dt>
          <dd>De regeling geldt nu en de aanvraagperiode loopt.</dd>
          <dt>Gesloten</dt>
          <dd>Het budget is op, of de aanvraagperiode is voorbij.</dd>
          <dt>Status onbekend</dt>
          <dd>
            De regeling geldt, maar de bron zegt niet of er nog budget is. Vraag dit na bij de gemeente.
          </dd>
        </dl>

        <h2>Belangrijk om te weten</h2>
        <ul>
          <li>
            {SITE.naam} is geen overheidswebsite en is niet verbonden aan gemeenten, provincies of RVO.
          </li>
          <li>
            De officiële regeling is altijd leidend. Controleer die voordat u een aanvraag doet of een
            offerte tekent.
          </li>
          <li>
            Veel regelingen hebben een budget dat op kan raken. Ook als hier “open” staat, kan het
            budget inmiddels op zijn.
          </li>
        </ul>

        <p className="gecontroleerd">
          Gegevens laatst bijgewerkt op {datumTekst(manifest().gemaakt_op)}.
        </p>
        <p>
          <Link href="/">Terug naar de homepage</Link>
        </p>
      </article>
      </div>
    </>
  );
}
