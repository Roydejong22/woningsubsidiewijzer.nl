"""Gemeentelijke en provinciale regelingen uit CVDR (lokaleregelgeving.overheid.nl)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from lxml import etree

from config.settings import TITEL_ANDER_ONDERWERP, TITEL_UITSLUITEN, ZOEKTERMEN
from subsidie_scraper.http import HttpClient
from subsidie_scraper.sources.namen import zelfde_organisatie, zoeknaam
from subsidie_scraper.tekst import EMAIL, verwijder_persoonsgegevens

SRU = "https://zoekservice.overheid.nl/sru/Search"
PER_PAGINA = 100
PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True)


@dataclass(frozen=True)
class CvdrRecord:
    cvdr_id: str            # CVDR123456, zonder versie
    versie: int
    titel: str
    organisatie: str
    geldig_vanaf: date | None
    geldig_tot: date | None  # laatste geldige dag
    ingetrokken: date | None
    xml_url: str
    bron_url: str

    def geldt_op(self, dag: date) -> bool:
        return ((self.geldig_vanaf is None or self.geldig_vanaf <= dag)
                and (self.geldig_tot is None or self.geldig_tot >= dag)
                and (self.ingetrokken is None or self.ingetrokken > dag))


def parse_xml(xml: str) -> etree._Element:
    return etree.fromstring(xml.encode("utf-8"), PARSER)


def veld(el: etree._Element, naam: str) -> str:
    gevonden = el.xpath(f".//*[local-name()='{naam}']")
    return "".join(gevonden[0].itertext()).strip() if gevonden else ""


def datum(tekst: str) -> date | None:
    return date.fromisoformat(tekst[:10]) if re.match(r"\d{4}-\d\d-\d\d", tekst) else None


def cql_tekst(waarde: str) -> str:
    return '"' + waarde.replace("\\", "\\\\").replace('"', '\\"') + '"'


def bouw_query(naam: str, soort: str, dag: date) -> str:
    """CQL voor regelingen die op `dag` gelden.

    De einddatum staat bewust in een NOT: `einddatum > dag` zou alle regelingen zonder
    einddatum overslaan, en dat zijn de meeste. De einddatum in CVDR is exclusief.
    """
    termen = " OR ".join(f"keyword={cql_tekst(t)}" for t in ZOEKTERMEN)
    return (f"(dcterms.creator={cql_tekst(zoeknaam(naam))}) AND (organisatietype=\"{soort}\")"
            f" AND (keyword=\"subsidie\") AND ({termen})"
            f" AND (overheidrg.inwerkingtredingDatum<=\"{dag}\")"
            f" NOT (overheidrg.uitwerkingtredingDatum<=\"{dag}\")")


def lees_zoekresultaat(xml: str) -> tuple[int, int, list[CvdrRecord]]:
    """(totaal aantal treffers, aantal records op deze pagina, gelezen records)"""
    root = parse_xml(xml)
    if fouten := root.xpath("//*[local-name()='diagnostic']//text()"):
        raise RuntimeError("SRU-fout: " + " ".join(" ".join(fouten).split()))
    aantal = root.xpath("//*[local-name()='numberOfRecords']/text()")
    if not aantal:
        raise RuntimeError("SRU-antwoord zonder numberOfRecords")
    records = []
    rijen = root.xpath("//*[local-name()='record']")
    for r in rijen:
        m = re.fullmatch(r"(CVDR\d+)_(\d+)", veld(r, "identifier"))
        if not m:
            continue
        einde = datum(veld(r, "uitwerkingtredingDatum"))
        records.append(CvdrRecord(
            cvdr_id=m[1], versie=int(m[2]), titel=" ".join(veld(r, "title").split()),
            organisatie=veld(r, "creator"),
            geldig_vanaf=datum(veld(r, "inwerkingtredingDatum")),
            geldig_tot=einde - timedelta(days=1) if einde else None,
            ingetrokken=datum(veld(r, "intrekkingRegeling")),
            xml_url=veld(r, "publicatieurl_xml"), bron_url=veld(r, "preferred_url")))
    return int(aantal[0]), len(rijen), records


def zoek(http: HttpClient, naam: str, soort: str, dag: date) -> list[CvdrRecord]:
    """Alle nu geldige kandidaat-regelingen van één gemeente of provincie."""
    query, start = bouw_query(naam, soort, dag), 1
    beste: dict[str, CvdrRecord] = {}
    while True:
        totaal, gelezen, records = lees_zoekresultaat(http.get_text(SRU, {
            "version": "1.2", "operation": "searchRetrieve", "x-connection": "cvdr",
            "startRecord": str(start), "maximumRecords": str(PER_PAGINA), "query": query,
        }, max_uren=http.s.sru_cache_uren))
        for r in records:
            if not r.geldt_op(dag) or not zelfde_organisatie(naam, r.organisatie):
                continue
            if r.cvdr_id not in beste or beste[r.cvdr_id].versie < r.versie:
                beste[r.cvdr_id] = r
        start += PER_PAGINA
        if start > totaal:
            return list(beste.values())
        if not gelezen:
            raise RuntimeError(f"Onvolledig zoekresultaat voor {naam}")


# -- tekst ----------------------------------------------------------------
# CVDR levert twee XML-formaten: het klassieke CVDR-formaat en STOP (Omgevingswet).
# Elementnamen vergelijken we in kleine letters, zodat één lijst voor beide werkt.
_BLOK = {"al", "kop", "li", "lijst", "row", "artikel", "lid", "hoofdstuk", "paragraaf",
         "afdeling", "titeldeel", "bijlage", "intitule", "preambule", "tussenkop", "table",
         "structuurtekst", "nota-toelichting", "br", "divisie", "divisietekst", "begrip",
         "regelingopschrift"}
_LOS = {"label", "nr", "titel", "entry", "lidnr", "li.nr", "nummer", "linummer", "lidnummer",
        "opschrift", "term"}
_ONDERTEKENING = {"ondertekening", "slotformulering", "sluiting"}


def _tekst(el: etree._Element, uit: list[str]) -> None:
    naam = etree.QName(el).localname.lower() if isinstance(el.tag, str) else ""
    if not naam or naam in _ONDERTEKENING:
        return
    if naam in _BLOK:
        uit.append("\n")
    uit.append(re.sub(r"\s+", " ", el.text or ""))
    for kind in el:
        _tekst(kind, uit)
        uit.append(re.sub(r"\s+", " ", kind.tail or ""))
    uit.append("\n" if naam in _BLOK else " " if naam in _LOS else "")


def xml_naar_tekst(xml: str) -> str:
    body = parse_xml(xml).xpath("//*[local-name()='body' or local-name()='RegelingVersie']")
    if not body:
        raise RuntimeError("onbekend XML-formaat, geen regelingtekst gevonden")
    uit: list[str] = []
    for kind in body[0]:
        if "metadata" not in str(kind.tag).lower() and "ExpressionIdentificatie" not in str(kind.tag):
            _tekst(kind, uit)
    regels = (" ".join(r.split()) for r in "".join(uit).split("\n"))
    return verwijder_persoonsgegevens("\n".join(r for r in regels if r))


def schoon_xml(xml: str) -> str:
    """Verwijder ondertekeningen en e-mailadressen voordat de XML in de cache komt."""
    root = parse_xml(xml)
    for el in root.xpath(
            "//*[translate(local-name(), 'OS', 'os')='ondertekening' or "
            "translate(local-name(), 'OS', 'os')='slotformulering' or local-name()='Sluiting']"):
        el.getparent().remove(el)
    return EMAIL.sub("[e-mailadres]", etree.tostring(root, encoding="unicode"))


def haal_tekst(http: HttpClient, record: CvdrRecord) -> str:
    # Een versie van een regeling verandert zelden; maandelijks opnieuw ophalen is genoeg.
    return xml_naar_tekst(http.get_text(record.xml_url, max_uren=24 * 30, schoon=schoon_xml))


def is_plafondbesluit(titel: str) -> bool:
    """Besluiten als 'Subsidiestaat 2026' vullen andere regelingen aan en zijn er zelf geen."""
    laag = titel.lower()
    return bool(re.search(r"subsidiestaat|(?:deel|subsidie)plafond", laag)
                and not re.search(r"regeling|verordening|nadere regel", laag))


# -- voorfilter -----------------------------------------------------------
_GELD = r"(?:subsidi|stimuleringslening|duurzaamheidslening|verzilverlening)"
_MAATREGEL = (r"(?:isol(?:atie|er)|zonnepane|zonne-energie|warmtepomp|kozijn|beglazing|\bglas\b|"
              r"hr\+\+|triple|thuisbatterij|thuisaccu|verduurza|energiebespar|"
              r"duurzaamheidsmaatregel|monument)")
_DICHTBIJ = re.compile(rf"{_GELD}[\s\S]{{0,400}}?{_MAATREGEL}|{_MAATREGEL}[\s\S]{{0,400}}?{_GELD}")


_WONEN = re.compile(rf"{_MAATREGEL}|duurza|energie|woning|wonen|monument|erfgoed|vve")


def is_kernregeling(titel: str) -> bool:
    """De titel noemt zelf een maatregel én geld: die lezen we als eerste uit."""
    laag = titel.lower()
    return bool(re.search(_MAATREGEL, laag) and re.search(_GELD, laag))


def reden_overslaan(titel: str, tekst: str) -> str | None:
    """Goedkoop filter vóór de LLM. Bij twijfel gaat een document door."""
    laag = titel.lower()
    for woord in TITEL_UITSLUITEN:
        # 'Subsidieregeling ... begroting 2026' kan wél een subsidie zijn; een mandaat nooit.
        if woord in laag and (woord == "mandaat" or "subsid" not in laag):
            return f"titel bevat '{woord}'"
    ander = next((w for w in TITEL_ANDER_ONDERWERP if w in laag), None)
    zakelijk = "mkb" in laag or "maatschappelijk vastgoed" in laag
    if ander and (zakelijk or not _WONEN.search(laag)):
        return f"titel gaat over '{ander}'"
    if is_kernregeling(titel):
        return None
    if _DICHTBIJ.search(tekst.lower()):
        return None
    return "geen maatregel in de buurt van het woord subsidie"
