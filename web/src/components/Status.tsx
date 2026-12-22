const REGELING: Record<string, { tekst: string; klasse: string }> = {
  open: { tekst: "Open", klasse: "status-open" },
  gesloten: { tekst: "Gesloten", klasse: "status-dicht" },
  verlopen: { tekst: "Verlopen", klasse: "status-dicht" },
  budget_op: { tekst: "Budget op", klasse: "status-dicht" },
  onbekend: { tekst: "Status onbekend", klasse: "status-onbekend" },
};

/** Status van één regeling, met een kleine stip in plaats van een gekleurd vlak. */
export function RegelingStatus({ status }: { status: string }) {
  const s = REGELING[status] ?? REGELING.onbekend;
  return <span className={`status ${s.klasse}`}>{s.tekst}</span>;
}

const PAGINA: Record<string, string> = {
  gemeentesubsidie: "status-open",
  alleen_provinciaal: "status-open",
  alleen_landelijk: "status-neutraal",
  geen_regeling: "status-neutraal",
  onbekend: "status-onbekend",
};

/** Samenvatting voor een gemeente en maatregel, zoals "Gemeentesubsidie". */
export function PaginaStatus({ status, tekst }: { status: string; tekst: string }) {
  return <span className={`status ${PAGINA[status] ?? "status-onbekend"}`}>{tekst}</span>;
}
