import path from "node:path";

/**
 * Map met de JSON-export van de scraper. Standaard ../export naast deze map.
 * Alleen nodig tijdens de build: alle pagina's worden vooraf gemaakt.
 */
export function dataMap(): string {
  return path.resolve(
    /*turbopackIgnore: true*/ process.env.DATA_DIR ?? path.join(process.cwd(), "..", "export"),
  );
}
