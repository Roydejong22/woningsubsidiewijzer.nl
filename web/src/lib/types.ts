// Vorm van de JSON-bestanden die `subsidie-scraper export` maakt.

export type Link = { naam: string; url: string };

export type MaatregelSlug =
  | "isolatie"
  | "zonnepanelen"
  | "kozijnen-glas"
  | "thuisbatterij"
  | "warmtepomp"
  | "monument";

export type Regeling = {
  id: number;
  niveau: "gemeente" | "provincie" | "regio";
  cvdr_id: string | null;
  titel: string;
  maatregel: MaatregelSlug;
  doelgroep: string[];
  bedrag_type: "vast" | "percentage" | "per_m2" | "lening" | "onbekend";
  bedrag: number | null;
  maximum: number | null;
  voorwaarden: string[];
  startdatum: string | null;
  deadline: string | null;
  subsidieplafond: number | null;
  stapelen: "ja" | "nee" | "onbekend";
  status: "open" | "gesloten" | "verlopen" | "onbekend" | string;
  bron_url: string;
  geldig_vanaf: string | null;
  geldig_tot: string | null;
  citaten: Record<string, string>;
  bedrag_tekst: string | null;
  laatst_gecontroleerd: string | null;
};

export type InControle = { titel: string; niveau: string; bron_url: string };

export type Tarief = {
  omschrijving: string;
  bedrag: number;
  eenheid: string | null;
  min_m2?: number | null;
  max_m2?: number | null;
  bron_url: string;
  citaat: string;
  maximum?: number | null;
};

export type Landelijk = {
  titel: string;
  bron_url: string;
  gecontroleerd_op: string;
  /** false: de landelijke regeling geldt hier niet (bv. ISDE-isolatie in Groningen). */
  beschikbaar: boolean;
  toelichting: string | null;
  in_controle?: boolean;
  status?: string;
  bedragen_vanaf?: string | null;
  aanvragen_vanaf?: string | null;
  tarieven?: Tarief[];
  maximum?: number | null;
  maximum_uitleg?: string | null;
  voorwaarden?: string[];
  doelgroep?: string[];
  stapelen?: string;
  stapelen_bron?: string | null;
};

type Basis<T extends string, I, L> = {
  paginatype: T;
  slug: string;
  url: string;
  meta_title: string;
  meta_description: string;
  breadcrumbs: Link[];
  content_kwaliteit: "lokaal" | "regionaal" | "alleen_landelijk";
  index: boolean;
  laatst_gecontroleerd: string | null;
  laatst_gecontroleerd_tekst: string | null;
  laatst_gewijzigd: string;
  interne_links: L;
  inhoud: I;
};

export type SubcategoriePagina = Basis<
  "subcategorie",
  {
    maatregel: { slug: MaatregelSlug; naam: string };
    gemeente: string;
    provincie: string;
    status: string;
    status_tekst: string;
    uitleg: string;
    gemeentelijk: Regeling[];
    provinciaal: Regeling[];
    niet_open: Regeling[];
    in_controle: InControle[];
    landelijk: Landelijk | null;
    geen_landelijke_regeling: string | null;
    dichtstbijzijnde_met_subsidie: (Link & { afstand_km: number })[];
    bronnen: { titel: string; url: string }[];
  },
  {
    gemeente: Link;
    provincie: Link;
    andere_maatregelen: Link[];
    buurgemeenten: Link[];
  }
>;

export type GemeentePagina = Basis<
  "gemeente",
  {
    gemeente: string;
    cbs_code: string;
    provincie: string;
    maatregelen: {
      slug: MaatregelSlug;
      naam: string;
      url: string;
      status: string;
      status_tekst: string;
      bedragen: string[];
    }[];
    provinciaal: Regeling[];
  },
  { provincie: Link; maatregelen: Link[]; buurgemeenten: Link[] }
>;

export type ProvinciePagina = Basis<
  "provincie",
  {
    provincie: string;
    provinciaal: Regeling[];
    gemeenten: (Link & { maatregelen_met_subsidie: MaatregelSlug[] })[];
  },
  { gemeenten: Link[] }
>;

export type MaatregelPagina = Basis<
  "maatregel",
  {
    maatregel: { slug: MaatregelSlug; naam: string };
    per_provincie: {
      provincie: string;
      url: string;
      gemeenten: (Link & { bedragen: string[] })[];
    }[];
    aantal_gemeenten: number;
    gemeenten_nagelopen: number;
    gemeenten_totaal: number;
    landelijk: Landelijk | null;
    geen_landelijke_regeling: string | null;
  },
  { gemeenten: string; andere_maatregelen: Link[] }
>;

export type OverzichtPagina = Basis<
  "gemeente-overzicht",
  { per_provincie: { provincie: string; url: string; gemeenten: Link[] }[] },
  { maatregelen: Link[] }
>;

export type ManifestRegel = {
  url: string;
  bestand: string;
  paginatype: string;
  content_kwaliteit: string;
  index: boolean;
  laatst_gewijzigd: string;
  hash: string;
};

export type Manifest = { gemaakt_op: string; aantal: number; paginas: ManifestRegel[] };
