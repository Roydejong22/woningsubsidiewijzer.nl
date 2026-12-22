/**
 * Herkenningsteken van de site: een letterlijke zin uit de officiële tekst,
 * met een indigo kantlijn, zoals een markering in de kantlijn van een verordening.
 */
export function Bronzin({
  tekst,
  bron,
  label,
}: {
  tekst: string;
  bron?: string | null;
  label?: string;
}) {
  return (
    <figure className="bronzin">
      {label && <div className="bronzin-label">{label}</div>}
      <blockquote>{tekst}</blockquote>
      {bron && <figcaption className="bronzin-bron">{bron}</figcaption>}
    </figure>
  );
}
