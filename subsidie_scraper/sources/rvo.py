"""Landelijke regelingen (ISDE) uit config/landelijk.json.

RVO publiceert de bedragen in lopende tekst en afbeeldingen. Automatisch uitlezen is te
foutgevoelig; daarom onderhoudt een mens het bestand. De code controleert wel bij elke run
of elk citaat nog letterlijk op rvo.nl staat. Zo niet, dan gaat de regeling naar review.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Literal

from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict, model_validator

from subsidie_scraper.extract.citation_check import bedrag_in_citaat, citaat_in_bron
from subsidie_scraper.http import HttpClient
from subsidie_scraper.tekst import datum_nl


class _Strikt(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Tarief(_Strikt):
    omschrijving: str
    bedrag: float
    eenheid: Literal["m2", "kW", "vast"]
    min_m2: float | None = None
    max_m2: float | None = None
    bron_url: str
    citaat: str

    @property
    def maximum(self) -> float | None:
        """Hoogste bedrag voor deze ene maatregel, zonder verdubbeling of bonussen."""
        if self.eenheid == "m2" and self.max_m2:
            return round(self.bedrag * self.max_m2, 2)
        return None


class Versie(_Strikt):
    geldig_vanaf: date
    geldig_tot: date | None = None
    aanvragen_vanaf: date | None = None
    budget_op: bool = False
    toelichting: str = ""
    tarieven: list[Tarief]

    def status(self, dag: date) -> str:
        if self.geldig_tot and dag > self.geldig_tot:
            return "verlopen"
        if self.budget_op:
            return "budget_op"
        if dag < (self.aanvragen_vanaf or self.geldig_vanaf):
            return "gesloten"
        return "open"

    @property
    def maximum(self) -> float | None:
        return max((t.maximum for t in self.tarieven if t.maximum), default=None)


class Stapelen(_Strikt):
    waarde: Literal["ja", "nee", "onbekend"]
    bron_url: str
    citaat: str


class Uitsluiting(_Strikt):
    provincies: list[str]
    gemeenten: list[str]
    toelichting: str
    bron_url: str
    citaat: str


class LandelijkeRegeling(_Strikt):
    id: str
    maatregel: str
    titel: str
    bron_url: str
    gecontroleerd_op: date
    doelgroep: list[str]
    voorwaarden: list[str]
    stapelen: Stapelen
    uitgesloten: Uitsluiting | None = None
    versies: list[Versie]

    @model_validator(mode="after")
    def _citaten(self) -> LandelijkeRegeling:
        for v in self.versies:
            for t in v.tarieven:
                if not bedrag_in_citaat(t.bedrag, t.citaat):
                    raise ValueError(f"{self.id}: bedrag {t.bedrag} staat niet in het citaat")
        return self

    def actief(self, dag: date) -> Versie | None:
        return next((v for v in self.versies if v.geldig_vanaf <= dag
                     and (v.geldig_tot is None or dag <= v.geldig_tot)), None)

    def komend(self, dag: date) -> Versie | None:
        return min((v for v in self.versies if v.geldig_vanaf > dag),
                   key=lambda v: v.geldig_vanaf, default=None)

    def geldt_in(self, gemeente_slug: str, provincie_slug: str) -> bool:
        u = self.uitgesloten
        return not (u and (gemeente_slug in u.gemeenten or provincie_slug in u.provincies))


class Landelijk(_Strikt):
    regelingen: list[LandelijkeRegeling]
    geen_landelijke_regeling: dict[str, str]


def laad(pad: Path) -> Landelijk:
    return Landelijk.model_validate(json.loads(pad.read_text(encoding="utf-8")))


def pagina_tekst(html: str) -> str:
    soep = BeautifulSoup(html, "lxml")
    body = soep.find("main") or soep
    for el in body(["script", "style", "svg"]):
        el.decompose()
    for el in body(["sup", "sub"]):  # 'm<sup>2</sup>' moet 'm2' worden
        el.replace_with(el.get_text())
    body.smooth()
    for el in body.find_all(["p", "li", "td", "th", "h1", "h2", "h3", "h4", "br", "div"]):
        el.insert_after("\n")
    return re.sub(r"\s+", " ", body.get_text()).strip()


def controleer(http: HttpClient, landelijk: Landelijk, dag: date, max_dagen: int) -> dict[str, list[str]]:
    """Per regeling-id de redenen waarom een mens ernaar moet kijken."""
    paginas: dict[str, str] = {}

    def bevat(url: str, citaat: str) -> bool:
        if url not in paginas:
            paginas[url] = pagina_tekst(http.get_text(url, max_uren=http.s.sru_cache_uren))
        return citaat_in_bron(citaat, paginas[url])

    uit: dict[str, list[str]] = {}
    for r in landelijk.regelingen:
        redenen = uit.setdefault(r.id, [])
        if (dag - r.gecontroleerd_op).days > max_dagen:
            redenen.append(f"laatste handmatige controle was op {datum_nl(r.gecontroleerd_op)}")
        citaten = [(r.stapelen.bron_url, r.stapelen.citaat)]
        if r.uitgesloten:
            citaten.append((r.uitgesloten.bron_url, r.uitgesloten.citaat))
        # Afgesloten versies hoeven niet meer op rvo.nl te staan.
        citaten += [(t.bron_url, t.citaat) for v in r.versies
                    if v.status(dag) not in ("verlopen", "budget_op") for t in v.tarieven]
        if r.actief(dag) is None:
            redenen.append("geen versie met bedragen voor de huidige datum")
        for url, citaat in citaten:
            try:
                if not bevat(url, citaat):
                    redenen.append(f"citaat niet meer gevonden op {url}: \"{citaat[:90]}\"")
            except Exception as e:  # een netwerkfout melden we; die telt niet als 'klopt'
                redenen.append(f"controle van {url} mislukt: {e}")
    return uit
