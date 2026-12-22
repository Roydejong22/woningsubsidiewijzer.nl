"""Gemeenteblad/Provinciaal blad: plafonds, aanvraagtermijnen en openstellingen.

Publicaties met een CVDR-koppeling slaan we over: die tekst staat geconsolideerd in CVDR.
Blijft over: losse besluiten, zoals 'subsidieplafond 2026' of 'openstelling'.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from bs4 import BeautifulSoup

from config.settings import ZOEKTERMEN
from subsidie_scraper.http import HttpClient
from subsidie_scraper.sources.cvdr import cql_tekst, datum, parse_xml, veld
from subsidie_scraper.sources.namen import zelfde_organisatie, zoeknaam
from subsidie_scraper.tekst import verwijder_persoonsgegevens

SRU = "https://repository.overheid.nl/sru"
PER_PAGINA = 100
_TITEL = re.compile(r"plafond|openstelling|aanvraagperiode|aanvraagtermijn|subsidiestaat|"
                    r"subsidieprogramma|uitputting|uitgeput|verlenging|wijziging|sluiting", re.I)


@dataclass(frozen=True)
class Bekendmaking:
    id: str
    titel: str
    datum: date | None
    bron_url: str


def bouw_query(naam: str, blad: str, vanaf: date) -> str:
    termen = " OR ".join(f"cql.textAndIndexes={cql_tekst(t)}" for t in ZOEKTERMEN)
    return (f"c.product-area==officielepublicaties AND w.publicatienaam=={cql_tekst(blad)}"
            f" AND dt.creator={cql_tekst(zoeknaam(naam))} AND dt.date>={vanaf}"
            f" AND cql.textAndIndexes=\"subsidie\" AND ({termen})")


def lees_zoekresultaat(xml: str, naam: str) -> tuple[int, int, list[Bekendmaking]]:
    root = parse_xml(xml)
    aantal = root.xpath("//*[local-name()='numberOfRecords']/text()")
    if not aantal:
        raise RuntimeError("SRU-fout: " + " ".join(" ".join(root.xpath("//text()")).split())[:300])
    rijen = root.xpath("//*[local-name()='record']")
    uit = []
    for r in rijen:
        titel = " ".join(veld(r, "title").split())
        if (veld(r, "betreftRegeling") or not _TITEL.search(titel) or "subsidie" not in titel.lower()
                or not zelfde_organisatie(naam, veld(r, "creator"))):
            continue
        uit.append(Bekendmaking(veld(r, "identifier"), titel,
                                datum(veld(r, "available") or veld(r, "date")), veld(r, "preferredUrl")))
    return int(aantal[0]), len(rijen), uit


def zoek(http: HttpClient, naam: str, niveau: str, dag: date) -> list[Bekendmaking]:
    blad = "Gemeenteblad" if niveau == "gemeente" else "Provinciaal blad"
    query = bouw_query(naam, blad, dag - timedelta(days=http.s.bekendmakingen_dagen))
    uit, start = [], 1
    while True:
        xml = http.get_text(SRU, {
            "operation": "searchRetrieve", "version": "2.0", "startRecord": str(start),
            "maximumRecords": str(PER_PAGINA), "query": query}, max_uren=http.s.sru_cache_uren)
        totaal, gelezen, rij = lees_zoekresultaat(xml, naam)
        uit += rij
        start += PER_PAGINA
        if start > totaal:
            return uit
        if not gelezen:
            raise RuntimeError(f"Onvolledig zoekresultaat voor {naam}")


def html_naar_tekst(html: str) -> str:
    """Opgeschoonde tekst zonder ondertekening; alleen dit komt in de cache."""
    body = BeautifulSoup(html, "lxml").find(id="broodtekst")
    if body is None:
        raise RuntimeError("Publicatie zonder broodtekst")
    for el in body(["script", "style", "nav", "svg"]):
        el.decompose()
    for el in body.find_all(["p", "li", "tr", "h1", "h2", "h3", "h4", "h5", "br", "div"]):
        el.insert_after("\n")
    for el in body.find_all(["td", "th"]):
        el.insert_after(" ")
    regels = (" ".join(r.split()) for r in body.get_text().split("\n"))
    return verwijder_persoonsgegevens("\n".join(r for r in regels if r))


def haal_tekst(http: HttpClient, b: Bekendmaking) -> str:
    return http.get_text(b.bron_url, max_uren=None, schoon=html_naar_tekst)
