import Link from "next/link";
import type { Link as L } from "@/lib/types";

export function Linklijst({
  titel,
  links,
  kolommen = false,
}: {
  titel: string;
  links: L[];
  kolommen?: boolean;
}) {
  if (!links.length) return null;
  return (
    <section className="linkblok">
      <h2>{titel}</h2>
      <ul className={kolommen ? "links kolommen" : "links"}>
        {links.map((l) => (
          <li key={l.url}>
            <Link href={l.url}>{l.naam}</Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
