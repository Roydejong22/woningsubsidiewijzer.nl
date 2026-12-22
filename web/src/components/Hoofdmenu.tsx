"use client";

import { useEffect, useId, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";

type Item = { naam: string; url: string };

/**
 * Op telefoon en tablet één menuknop die de links uitklapt, vanaf desktopbreedte
 * staan de links gewoon naast het logo. Zonder JavaScript toont de layout de links via <noscript>.
 */
export function Hoofdmenu({ items, extra }: { items: Item[]; extra: Item }) {
  const [open, setOpen] = useState(false);
  const pad = usePathname();
  const id = useId();

  useEffect(() => setOpen(false), [pad]);
  useEffect(() => {
    if (!open) return;
    const sluit = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", sluit);
    return () => window.removeEventListener("keydown", sluit);
  }, [open]);

  return (
    <nav aria-label="Hoofdmenu" className={`hoofdmenu${open ? " open" : ""}`}>
      <button
        type="button"
        className="menuknop"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
          {open ? <path d="M18 6 6 18M6 6l12 12" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
        </svg>
        Menu
      </button>
      <ul id={id}>
        {items.map((m) => (
          <li key={m.url}>
            <Link href={m.url} aria-current={pad === m.url ? "page" : undefined}>
              {m.naam}
            </Link>
          </li>
        ))}
        <li className="menu-scheiding">
          <Link href={extra.url} aria-current={pad === extra.url ? "page" : undefined}>
            {extra.naam}
          </Link>
        </li>
      </ul>
    </nav>
  );
}
