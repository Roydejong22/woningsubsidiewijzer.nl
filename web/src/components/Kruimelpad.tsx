import Link from "next/link";
import type { Link as L } from "@/lib/types";
import { absoluut } from "@/lib/site";

export function Kruimelpad({ items }: { items: L[] }) {
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((it, i) => ({
      "@type": "ListItem",
      position: i + 1,
      name: it.naam,
      item: absoluut(it.url),
    })),
  };
  return (
    <nav aria-label="Kruimelpad" className="kruimelpad">
      <ol>
        {items.map((it, i) => (
          <li key={it.url}>
            {i < items.length - 1 ? (
              <Link href={it.url}>{it.naam}</Link>
            ) : (
              <span aria-current="page">{it.naam}</span>
            )}
          </li>
        ))}
      </ol>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd).replace(/</g, "\\u003c") }}
      />
    </nav>
  );
}
