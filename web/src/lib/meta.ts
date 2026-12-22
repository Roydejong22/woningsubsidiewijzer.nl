import type { Metadata } from "next";
import { SITE, absoluut } from "./site";

type MetaBron = {
  url: string;
  meta_title: string;
  meta_description: string;
  index: boolean;
};

/**
 * Metadata uit een exportpagina. Pagina's met alleen landelijke informatie
 * krijgen noindex (follow blijft aan), zodat Google geen dunne pagina's indexeert.
 */
export function metaVan(p: MetaBron): Metadata {
  return {
    title: p.meta_title,
    description: p.meta_description,
    alternates: { canonical: absoluut(p.url) },
    robots: p.index ? { index: true, follow: true } : { index: false, follow: true },
    openGraph: {
      title: p.meta_title,
      description: p.meta_description,
      url: absoluut(p.url),
      siteName: SITE.naam,
      locale: "nl_NL",
      type: "website",
    },
  };
}
