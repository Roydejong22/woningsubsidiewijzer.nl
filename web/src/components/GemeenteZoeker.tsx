"use client";

import { useId, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

type Item = { naam: string; provincie: string; url: string };

function normaal(s: string): string {
  return s
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]/g, "");
}

/**
 * Zoekbox voor gemeenten. Werkt met toetsenbord (pijltjes en Enter).
 * `doel` bepaalt waar je heen gaat: de gemeentepagina of direct een maatregel.
 */
export function GemeenteZoeker({
  gemeenten,
  maatregel,
  label = "Zoek uw gemeente",
}: {
  gemeenten: Item[];
  maatregel?: string;
  label?: string;
}) {
  const router = useRouter();
  const id = useId();
  const [q, setQ] = useState("");
  const [actief, setActief] = useState(0);

  const resultaten = useMemo(() => {
    const n = normaal(q);
    if (!n) return [];
    const begin = gemeenten.filter((g) => normaal(g.naam).startsWith(n));
    const midden = gemeenten.filter(
      (g) => !normaal(g.naam).startsWith(n) && normaal(g.naam).includes(n),
    );
    return [...begin, ...midden].slice(0, 8);
  }, [q, gemeenten]);

  function doelVan(item: Item): string {
    if (!maatregel) return item.url;
    const slug = item.url.split("/").filter(Boolean).at(-1);
    return `/${maatregel}/${slug}/`;
  }

  function ga(item: Item | undefined) {
    if (item) router.push(doelVan(item));
  }

  return (
    <form
      className="zoeker"
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        ga(resultaten[actief]);
      }}
    >
      <label htmlFor={`${id}-in`}>{label}</label>
      <div className="zoeker-veld">
        <input
          id={`${id}-in`}
          type="search"
          autoComplete="off"
          placeholder="Bijv. Utrecht of Zwolle"
          value={q}
          role="combobox"
          aria-expanded={resultaten.length > 0}
          aria-controls={`${id}-lijst`}
          aria-activedescendant={resultaten.length ? `${id}-${actief}` : undefined}
          onChange={(e) => {
            setQ(e.target.value);
            setActief(0);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setActief((a) => Math.min(a + 1, resultaten.length - 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActief((a) => Math.max(a - 1, 0));
            } else if (e.key === "Escape") {
              setQ("");
            }
          }}
        />
        <button type="submit">Zoeken</button>
      </div>
      {resultaten.length > 0 && (
        <ul id={`${id}-lijst`} role="listbox" className="zoeker-lijst">
          {resultaten.map((g, i) => (
            <li
              key={g.url}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === actief}
              onMouseDown={(e) => {
                e.preventDefault();
                ga(g);
              }}
              onMouseEnter={() => setActief(i)}
            >
              <span>{g.naam}</span>
              <span className="sub">{g.provincie}</span>
            </li>
          ))}
        </ul>
      )}
      {q && resultaten.length === 0 && (
        <p className="zoeker-leeg">Geen gemeente gevonden met “{q}”</p>
      )}
    </form>
  );
}
