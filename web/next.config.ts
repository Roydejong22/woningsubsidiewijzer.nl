import type { NextConfig } from "next";
import { leesRedirects } from "./src/lib/redirects";

const nextConfig: NextConfig = {
  // De export van de scraper gebruikt overal URL's met een slash aan het eind.
  trailingSlash: true,
  // Minder geheugen tijdens de build: er worden ruim 2.400 pagina's gemaakt.
  experimental: { cpus: 2 },
  async redirects() {
    return leesRedirects();
  },
};

export default nextConfig;
