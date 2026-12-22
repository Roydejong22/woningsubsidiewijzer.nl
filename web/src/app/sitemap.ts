import type { MetadataRoute } from "next";
import { manifest } from "@/lib/data";
import { absoluut } from "@/lib/site";

/** Alleen pagina's met eigen lokale of regionale inhoud (index: true in het manifest). */
export default function sitemap(): MetadataRoute.Sitemap {
  const m = manifest();
  const paginas: MetadataRoute.Sitemap = [
    { url: absoluut("/"), lastModified: m.gemaakt_op },
    { url: absoluut("/werkwijze/"), lastModified: m.gemaakt_op },
  ];
  for (const p of m.paginas) {
    if (p.index) paginas.push({ url: absoluut(p.url), lastModified: p.laatst_gewijzigd });
  }
  return paginas;
}
