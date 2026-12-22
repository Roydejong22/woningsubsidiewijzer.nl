import Link from "next/link";
import { GemeenteZoeker } from "@/components/GemeenteZoeker";
import { zoeklijst } from "@/lib/data";

export default function NotFound() {
  return (
    <div className="smal pagina">
      <h1>Deze pagina bestaat niet</h1>
      <p className="inleiding">
        Misschien is de gemeente heringedeeld of hernoemd. Zoek hieronder de gemeente zoals die nu
        heet.
      </p>
      <GemeenteZoeker gemeenten={zoeklijst()} />
      <p>
        <Link href="/">Naar de homepage</Link>
      </p>
    </div>
  );
}
