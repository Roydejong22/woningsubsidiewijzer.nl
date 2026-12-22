// Lijniconen uit lucide (ISC-licentie), 16px met een lijndikte van 1,5.

const PADEN = {
  pijl: ["m9 18 6-6-6-6"],
  vink: ["M20 6 9 17l-5-5"],
  extern: ["M15 3h6v6", "M10 14 21 3", "M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"],
  zoek: ["m21 21-4.34-4.34", "M19 11a8 8 0 1 1-16 0 8 8 0 0 1 16 0Z"],
} as const;

export type IcoonNaam = keyof typeof PADEN;

export function Icoon({ naam, grootte = 16 }: { naam: IcoonNaam; grootte?: number }) {
  return (
    <svg
      className="icoon"
      width={grootte}
      height={grootte}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {PADEN[naam].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
