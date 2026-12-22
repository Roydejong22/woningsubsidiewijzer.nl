"""Bouwt de inhoud van alle pagina's uit de database.

Drie regels bewaken de betrouwbaarheid:
1. Een item met needs_review telt nergens mee en staat zonder bedragen in `in_controle`.
2. "Geen gemeentesubsidie" zeggen we alleen als de gemeente volledig is nagelopen.
   Anders is de status `onbekend` en komt de pagina niet in de index.
3. Optellen gebeurt alleen als elk bedrag bekend is en elke regeling stapelen toestaat.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from math import hypot
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from config.settings import MAATREGELEN, Settings
from subsidie_scraper.db.models import Brondocument, Gemeente, Provincie, Regeling
from subsidie_scraper.sources import rvo
from subsidie_scraper.tekst import datum_nl, euro

Pagina = dict[str, Any]
WONINGEIGENAAR = {"eigenaar-bewoner", "monumenteigenaar"}
ACTUEEL = {"open", "onbekend"}  # 'onbekend' = van kracht, maar we weten niet of er nog budget is
STATUS_TEKST = {
    "gemeentesubsidie": "Gemeentesubsidie",
    "alleen_provinciaal": "Alleen provinciale subsidie",
    "alleen_landelijk": "Alleen landelijke subsidie",
    "geen_regeling": "Geen regeling gevonden",
    "onbekend": "Nog niet volledig gecontroleerd",
}


def max_bedrag(r: Regeling) -> float | None:
    """Het hoogste subsidiebedrag, alleen als dat echt vaststaat. Leningen tellen niet."""
    if r.bedrag_type == "lening":
        return None
    return r.maximum if r.maximum is not None else (r.bedrag if r.bedrag_type == "vast" else None)


def regeling_dict(r: Regeling) -> dict[str, Any]:
    d = {k: getattr(r, k) for k in (
        "id", "niveau", "cvdr_id", "titel", "maatregel", "doelgroep", "bedrag_type", "bedrag",
        "maximum", "voorwaarden", "startdatum", "deadline", "subsidieplafond", "stapelen",
        "status", "bron_url", "geldig_vanaf", "geldig_tot", "citaten")}
    d["bedrag_tekst"] = bedrag_tekst(r)
    d["laatst_gecontroleerd"] = r.laatst_gecontroleerd.date()
    return d


def bedrag_tekst(r: Regeling) -> str | None:
    tot = f", maximaal {euro(r.maximum)}" if r.maximum is not None else ""
    if r.bedrag_type == "lening":
        hoogste = r.maximum if r.maximum is not None else r.bedrag
        return f"lening tot {euro(hoogste)}" if hoogste is not None else "lening"
    if r.bedrag is None:
        return f"maximaal {euro(r.maximum)}" if r.maximum is not None else None
    if r.bedrag_type == "percentage":
        return f"{r.bedrag:g}%".replace(".", ",") + " van de kosten" + tot
    if r.bedrag_type == "per_m2":
        return f"{euro(r.bedrag)} per m2{tot}"
    return euro(r.bedrag) + (tot if r.maximum != r.bedrag else "")


@dataclass
class Groep:
    """Regelingen van één niveau voor één maatregel, al verdeeld naar bruikbaarheid."""
    actueel: list[Regeling] = field(default_factory=list)
    niet_open: list[Regeling] = field(default_factory=list)  # gesloten of budget op
    in_controle: list[Regeling] = field(default_factory=list)


class Site:
    def __init__(self, db: Session, s: Settings, dag: date):
        self.s, self.dag = s, dag
        self.landelijk = rvo.laad(s.landelijk_pad)
        self.gemeenten = sorted(db.scalars(select(Gemeente).where(Gemeente.actief)),
                                key=lambda g: g.slug)
        self.provincies = sorted(db.scalars(select(Provincie)), key=lambda p: p.slug)
        self.prov = {p.id: p for p in self.provincies}
        self.op_code = {g.cbs_code: g for g in self.gemeenten}
        self.per_provincie: dict[int, list[Gemeente]] = defaultdict(list)
        for g in self.gemeenten:
            self.per_provincie[g.provincie_id].append(g)

        self.groepen: dict[tuple[str, int, str], Groep] = defaultdict(Groep)
        self.landelijk_rij: dict[str, Regeling] = {}
        for r in db.scalars(select(Regeling).order_by(Regeling.id)):
            if r.niveau == "landelijk":
                self.landelijk_rij[r.sleutel] = r
                continue
            if r.status == "verlopen" or not r.is_particulier or not WONINGEIGENAAR & set(r.doelgroep):
                continue
            eigenaar = r.gemeente_id if r.niveau == "gemeente" else r.provincie_id
            groep = self.groepen[r.niveau, eigenaar or 0, r.maatregel]
            (groep.in_controle if r.needs_review else
             groep.actueel if r.status in ACTUEEL else groep.niet_open).append(r)

        # Eigenaren waarvan nog tekst op extractie of beoordeling wacht.
        self.wachtend: set[tuple[str, int]] = set()
        for d in db.scalars(select(Brondocument).where(
                Brondocument.soort == "cvdr", Brondocument.overgeslagen.is_(None))):
            if d.geextraheerd_hash != d.brontekst_hash or d.extractie_fout:
                self.wachtend.add((d.niveau, d.gemeente_id or d.provincie_id or 0))

        self.met_subsidie = {m: [g for g in self.gemeenten if self.groepen["gemeente", g.id, m].actueel]
                             for m in MAATREGELEN}

    # -- bouwstenen -------------------------------------------------------
    def groep(self, niveau: str, eigenaar: int, maatregel: str) -> Groep:
        return self.groepen.get((niveau, eigenaar, maatregel)) or Groep()

    def volledig(self, niveau: str, org: Gemeente | Provincie, maatregel: str) -> bool:
        """Weten we zeker dat we niets missen?"""
        return (org.laatst_gescraped is not None and (niveau, org.id) not in self.wachtend
                and not self.groep(niveau, org.id, maatregel).in_controle)

    def isde(self, g: Gemeente, maatregel: str) -> dict[str, Any] | None:
        """De landelijke regeling, of de reden waarom die hier niet geldt."""
        lr = next((x for x in self.landelijk.regelingen if x.maatregel == maatregel), None)
        if lr is None:
            return None
        basis = {"titel": lr.titel, "bron_url": lr.bron_url, "gecontroleerd_op": lr.gecontroleerd_op}
        if not lr.geldt_in(g.slug, self.prov[g.provincie_id].slug):
            assert lr.uitgesloten
            return basis | {"beschikbaar": False, "toelichting": lr.uitgesloten.toelichting}
        rij = self.landelijk_rij.get(lr.id)
        if rij is None or rij.needs_review:
            return basis | {"beschikbaar": True, "in_controle": True, "status": "onbekend",
                            "toelichting": "Wij controleren de bedragen. Kijk op rvo.nl voor de actuele bedragen.",
                            "tarieven": [], "maximum": None, "voorwaarden": []}
        nu, straks = lr.actief(self.dag), lr.komend(self.dag)
        # Is de pot leeg, dan heeft een bezoeker alleen nog iets aan de bedragen van straks.
        v = straks if straks and (nu is None or nu.budget_op) else nu
        if v is None:
            return None
        return basis | {
            "beschikbaar": True, "in_controle": False,
            "status": nu.status(self.dag) if nu else "gesloten",
            "toelichting": _zonder_herhaling(nu.toelichting if nu else "",
                                             v.toelichting if v is not nu else ""),
            "bedragen_vanaf": v.geldig_vanaf, "aanvragen_vanaf": v.aanvragen_vanaf,
            "tarieven": [t.model_dump() | {"maximum": t.maximum} for t in v.tarieven],
            "maximum": v.maximum,
            "maximum_uitleg": "hoogste tarief × maximale oppervlakte, voor één maatregel",
            "voorwaarden": lr.voorwaarden, "doelgroep": lr.doelgroep,
            "stapelen": lr.stapelen.waarde, "stapelen_bron": lr.stapelen.bron_url}

    def status(self, g: Gemeente, m: str) -> str:
        if self.groep("gemeente", g.id, m).actueel:
            return "gemeentesubsidie"
        if not self.volledig("gemeente", g, m):
            return "onbekend"
        p = self.prov[g.provincie_id]
        if self.groep("provincie", p.id, m).actueel:
            return "alleen_provinciaal"
        if not self.volledig("provincie", p, m):
            return "onbekend"
        isde = self.isde(g, m)
        return "alleen_landelijk" if isde and isde["beschikbaar"] else "geen_regeling"

    def kwaliteit(self, g: Gemeente, m: str) -> str:
        if self.groep("gemeente", g.id, m).actueel:
            return "lokaal"
        return "regionaal" if self.groep("provincie", g.provincie_id, m).actueel else "alleen_landelijk"

    def in_index(self, kwaliteit: str, status: str | None = None) -> bool:
        # Pagina's waarvan we de status niet weten, horen niet in Google.
        return status != "onbekend" and {"lokaal": self.s.index_lokaal,
                                         "regionaal": self.s.index_regionaal,
                                         "alleen_landelijk": self.s.index_alleen_landelijk}[kwaliteit]

    def stapeling(self, gem: Groep, prov: Groep, isde: dict[str, Any] | None) -> dict[str, Any] | None:
        lokaal = gem.actueel + prov.actueel
        # Bij meer regelingen per niveau is onbekend of die elkaar uitsluiten.
        if not lokaal or len(gem.actueel) > 1 or len(prov.actueel) > 1 or gem.in_controle or prov.in_controle:
            return None
        if any(r.stapelen != "ja" or r.status != "open" or max_bedrag(r) is None for r in lokaal):
            return None
        posten = [{"titel": r.titel, "niveau": r.niveau, "maximum": max_bedrag(r)} for r in lokaal]
        if isde and isde["beschikbaar"]:
            if isde["status"] != "open" or isde["maximum"] is None or isde["stapelen"] != "ja":
                return None
            posten.append({"titel": isde["titel"], "niveau": "landelijk", "maximum": isde["maximum"]})
        if len(posten) < 2:
            return None
        return {"posten": posten, "totaal": round(sum(p["maximum"] for p in posten), 2),
                "toelichting": "Theoretisch maximum voor één maatregel. U krijgt nooit meer dan de werkelijke kosten."}

    def dichtstbij(self, g: Gemeente, m: str, aantal: int = 5) -> list[dict[str, Any]]:
        afstand = sorted((hypot(g.x - x.x, g.y - x.y), x.slug, x) for x in self.met_subsidie[m] if x is not g)
        return [{"naam": x.naam, "url": f"/{m}/{x.slug}/", "afstand_km": round(d / 1000, 1)}
                for d, _, x in afstand[:aantal]]

    def gecontroleerd(self, *momenten: datetime | date | None) -> date | None:
        """De oudste controle telt: de pagina is zo actueel als het zwakste onderdeel."""
        if not momenten or any(m is None for m in momenten):
            return None
        return min(m.date() if isinstance(m, datetime) else m for m in momenten if m is not None)

    def buren(self, g: Gemeente, pad: str) -> list[dict[str, Any]]:
        uit = [self.op_code[b["cbs_code"]] for b in g.buurgemeenten if b["cbs_code"] in self.op_code]
        return [{"naam": b.naam, "url": f"/{pad}/{b.slug}/"} for b in uit[:5]]

    def _pagina(self, paginatype: str, slug: str, url: str, kruimels: list[tuple[str, str]], titel: str,
                omschrijving: str, kwaliteit: str, index: bool, gecontroleerd: date | None,
                links: dict[str, Any], inhoud: dict[str, Any]) -> Pagina:
        return {"paginatype": paginatype, "slug": slug, "url": url,
                "meta_title": titel, "meta_description": omschrijving,
                "breadcrumbs": [{"naam": n, "url": u} for n, u in [("Home", "/"), *kruimels]],
                "content_kwaliteit": kwaliteit, "index": index,
                "laatst_gecontroleerd": gecontroleerd,
                "laatst_gecontroleerd_tekst": f"Laatst gecontroleerd op {datum_nl(gecontroleerd)}" if gecontroleerd else None,
                "interne_links": links, "inhoud": inhoud}

    # -- pagina's ---------------------------------------------------------
    def subcategorie(self, g: Gemeente, m: str) -> Pagina:
        p = self.prov[g.provincie_id]
        gem, prov = self.groep("gemeente", g.id, m), self.groep("provincie", p.id, m)
        isde, status, kwaliteit = self.isde(g, m), self.status(g, m), self.kwaliteit(g, m)
        naam = MAATREGELEN[m]["naam"]
        alternatieven = self.dichtstbij(g, m) if status != "gemeentesubsidie" else []
        bronnen = [{"titel": r.titel, "url": r.bron_url} for r in
                   [*gem.actueel, *gem.niet_open, *gem.in_controle, *prov.actueel, *prov.niet_open, *prov.in_controle]]
        if isde:
            bronnen.append({"titel": isde["titel"], "url": isde["bron_url"]})
        return self._pagina(
            "subcategorie", g.slug, f"/{m}/{g.slug}/",
            [(naam, f"/{m}/"), (g.naam, f"/{m}/{g.slug}/")],
            f"{MAATREGELEN[m]['meta']} gemeente {g.naam} ({self.dag.year})",
            self._omschrijving(g, m, status, gem, prov, isde), kwaliteit, self.in_index(kwaliteit, status),
            # Zolang de status onbekend is, beweren we ook niet dat alles is gecontroleerd.
            None if status == "onbekend" else self.gecontroleerd(
                g.laatst_gescraped, p.laatst_gescraped, *([isde["gecontroleerd_op"]] if isde else [])),
            {"gemeente": {"naam": g.naam, "url": f"/gemeente/{g.slug}/"},
             "provincie": {"naam": p.naam, "url": f"/provincie/{p.slug}/"},
             "andere_maatregelen": [{"naam": MAATREGELEN[x]["naam"], "url": f"/{x}/{g.slug}/"} for x in MAATREGELEN if x != m],
             "buurgemeenten": self.buren(g, m)},
            {"maatregel": {"slug": m, "naam": naam}, "gemeente": g.naam, "provincie": p.naam,
             "status": status, "status_tekst": STATUS_TEKST[status], "uitleg": self._uitleg(g, m, status),
             "gemeentelijk": [regeling_dict(r) for r in gem.actueel],
             "provinciaal": [regeling_dict(r) for r in prov.actueel],
             "niet_open": [regeling_dict(r) for r in gem.niet_open + prov.niet_open],
             "in_controle": [{"titel": r.titel, "niveau": r.niveau, "bron_url": r.bron_url}
                             for r in gem.in_controle + prov.in_controle],
             "landelijk": isde, "geen_landelijke_regeling": self.landelijk.geen_landelijke_regeling.get(m),
             "stapelberekening": self.stapeling(gem, prov, isde),
             "dichtstbijzijnde_met_subsidie": alternatieven, "bronnen": bronnen})

    def _uitleg(self, g: Gemeente, m: str, status: str) -> str:
        wat = MAATREGELEN[m]["naam"].lower()
        niet_open = self.groep("gemeente", g.id, m).niet_open
        if status == "gemeentesubsidie":
            return f"De gemeente {g.naam} heeft een regeling voor {wat}. Controleer bij de bron of er nog budget is."
        if status == "onbekend":
            return f"Wij hebben de regelingen voor {wat} in {g.naam} nog niet volledig gecontroleerd."
        if niet_open:
            return f"De gemeentelijke regeling voor {wat} in {g.naam} is nu niet open voor aanvragen."
        return f"Wij vonden geen gemeentelijke subsidie voor {wat} in {g.naam}."

    def _omschrijving(self, g: Gemeente, m: str, status: str, gem: Groep, prov: Groep,
                      isde: dict[str, Any] | None) -> str:
        wat = MAATREGELEN[m]["naam"].lower()
        if status == "onbekend":
            return f"Subsidie voor {wat} in {g.naam}: bekijk de landelijke regelingen en de officiële bronnen."
        if status in ("gemeentesubsidie", "alleen_provinciaal"):
            wie = f"de gemeente {g.naam}" if status == "gemeentesubsidie" else f"de provincie {self.prov[g.provincie_id].naam}"
            bedragen = [b for r in (gem if status == "gemeentesubsidie" else prov).actueel if (b := max_bedrag(r))]
            hoeveel = f" tot {euro(max(bedragen))}" if bedragen else ""
            return f"Subsidie{hoeveel} voor {wat} via {wie}. Bekijk de voorwaarden, de bronnen en de landelijke regeling."
        begin = "Gemeentesubsidie nu niet open" if gem.niet_open else "Geen gemeentesubsidie"
        if isde and isde["beschikbaar"]:
            hoeveel = f" tot {euro(isde['maximum'])}" if isde["maximum"] else ""
            wanneer = (f", aan te vragen vanaf {datum_nl(isde['aanvragen_vanaf'])}"
                       if isde["status"] != "open" and isde.get("aanvragen_vanaf") else "")
            return f"{begin}, wel landelijke ISDE{hoeveel}{wanneer}. Bekijk de voorwaarden voor {wat} in {g.naam}."
        return f"{begin} en geen ISDE voor {wat} in {g.naam}. Bekijk gemeenten in de buurt die wel subsidie geven."

    def gemeente_hub(self, g: Gemeente) -> Pagina:
        p = self.prov[g.provincie_id]
        statussen = {m: self.status(g, m) for m in MAATREGELEN}
        kwaliteiten = {self.kwaliteit(g, m) for m in MAATREGELEN}
        kwaliteit = next(k for k in ("lokaal", "regionaal", "alleen_landelijk") if k in kwaliteiten)
        eigen = [m for m, st in statussen.items() if st == "gemeentesubsidie"]
        onbekend = "onbekend" in statussen.values()
        if eigen:
            namen = ", ".join(MAATREGELEN[m]["naam"].lower() for m in eigen)
            tekst = f"Subsidie van de gemeente {g.naam} voor: {namen}. Bekijk ook provinciale en landelijke regelingen."
        elif onbekend:
            tekst = f"Subsidies voor het verduurzamen van uw woning in {g.naam}: gemeente, provincie en ISDE."
        else:
            tekst = f"Geen gemeentesubsidie gevonden in {g.naam}. Bekijk de provinciale en landelijke regelingen voor uw woning."
        prov_regelingen = [r for m in MAATREGELEN for r in self.groep("provincie", p.id, m).actueel]
        return self._pagina(
            "gemeente", g.slug, f"/gemeente/{g.slug}/",
            [("Gemeenten", "/gemeente/"), (p.naam, f"/provincie/{p.slug}/"), (g.naam, f"/gemeente/{g.slug}/")],
            f"Subsidie verduurzaming gemeente {g.naam} ({self.dag.year})", tekst, kwaliteit,
            self.in_index(kwaliteit, "onbekend" if onbekend and not eigen else None),
            self.gecontroleerd(g.laatst_gescraped, p.laatst_gescraped),
            {"provincie": {"naam": p.naam, "url": f"/provincie/{p.slug}/"},
             "maatregelen": [{"naam": MAATREGELEN[m]["naam"], "url": f"/{m}/{g.slug}/"} for m in MAATREGELEN],
             "buurgemeenten": self.buren(g, "gemeente")},
            {"gemeente": g.naam, "cbs_code": g.cbs_code, "provincie": p.naam,
             "maatregelen": [{"slug": m, "naam": MAATREGELEN[m]["naam"], "url": f"/{m}/{g.slug}/",
                              "status": st, "status_tekst": STATUS_TEKST[st],
                              "bedragen": [t for r in self.groep("gemeente", g.id, m).actueel if (t := bedrag_tekst(r))]}
                             for m, st in statussen.items()],
             "provinciaal": [regeling_dict(r) for r in prov_regelingen]})

    def provincie_hub(self, p: Provincie) -> Pagina:
        gemeenten = self.per_provincie[p.id]
        regelingen = [r for m in MAATREGELEN for r in self.groep("provincie", p.id, m).actueel]
        lokaal = {g.id for m in MAATREGELEN for g in self.met_subsidie[m]}
        kwaliteit = ("regionaal" if regelingen else
                     "lokaal" if any(g.id in lokaal for g in gemeenten) else "alleen_landelijk")
        return self._pagina(
            "provincie", p.slug, f"/provincie/{p.slug}/", [(p.naam, f"/provincie/{p.slug}/")],
            f"Subsidie verduurzaming provincie {p.naam} ({self.dag.year})",
            f"Subsidies voor het verduurzamen van uw woning in {p.naam}: bekijk alle {len(gemeenten)} gemeenten en de provinciale regelingen.",
            kwaliteit, self.s.index_hubs,
            self.gecontroleerd(p.laatst_gescraped),
            {"gemeenten": [{"naam": g.naam, "url": f"/gemeente/{g.slug}/"} for g in gemeenten]},
            {"provincie": p.naam, "provinciaal": [regeling_dict(r) for r in regelingen],
             "gemeenten": [{"naam": g.naam, "url": f"/gemeente/{g.slug}/",
                            "maatregelen_met_subsidie": [m for m in MAATREGELEN if self.groep("gemeente", g.id, m).actueel]}
                           for g in gemeenten]})

    def maatregel_hub(self, m: str) -> Pagina:
        met = self.met_subsidie[m]
        naam = MAATREGELEN[m]["naam"]
        lr = next((x for x in self.landelijk.regelingen if x.maatregel == m), None)
        groepen = []
        for p in self.provincies:
            rij = [g for g in met if g.provincie_id == p.id]
            if rij:
                groepen.append({"provincie": p.naam, "url": f"/provincie/{p.slug}/", "gemeenten": [
                    {"naam": g.naam, "url": f"/{m}/{g.slug}/",
                     "bedragen": [t for r in self.groep("gemeente", g.id, m).actueel if (t := bedrag_tekst(r))]}
                    for g in rij]})
        # Zolang gemeenten ontbreken, mag de pagina niet suggereren dat de lijst compleet is.
        nagelopen = sum(self.volledig("gemeente", g, m) for g in self.gemeenten)
        aantal = f"{len(met)} {'gemeente' if len(met) == 1 else 'gemeenten'}"
        return self._pagina(
            "maatregel", m, f"/{m}/", [(naam, f"/{m}/")],
            f"{MAATREGELEN[m]['meta']} per gemeente ({self.dag.year})",
            f"Subsidie voor {naam.lower()}: wij vonden {aantal} met een eigen regeling. Zoek uw gemeente en bekijk de voorwaarden.",
            "lokaal" if met else "alleen_landelijk", self.s.index_hubs,
            self.gecontroleerd(*(g.laatst_gescraped for g in self.gemeenten if g.laatst_gescraped)),
            {"gemeenten": "/gemeente/", "andere_maatregelen": [
                {"naam": MAATREGELEN[x]["naam"], "url": f"/{x}/"} for x in MAATREGELEN if x != m]},
            {"maatregel": {"slug": m, "naam": naam}, "per_provincie": groepen, "aantal_gemeenten": len(met),
             "gemeenten_nagelopen": nagelopen, "gemeenten_totaal": len(self.gemeenten),
             "landelijk": {"titel": lr.titel, "bron_url": lr.bron_url} if lr else None,
             "geen_landelijke_regeling": self.landelijk.geen_landelijke_regeling.get(m)})

    def gemeente_overzicht(self) -> Pagina:
        return self._pagina(
            "gemeente-overzicht", "index", "/gemeente/", [("Gemeenten", "/gemeente/")],
            f"Subsidie verduurzaming per gemeente ({self.dag.year})",
            f"Alle {len(self.gemeenten)} gemeenten van A tot Z. Zoek uw gemeente en bekijk welke subsidies er zijn voor uw woning.",
            "lokaal" if any(self.met_subsidie.values()) else "alleen_landelijk", self.s.index_hubs,
            self.gecontroleerd(*(g.laatst_gescraped for g in self.gemeenten if g.laatst_gescraped)),
            {"maatregelen": [{"naam": v["naam"], "url": f"/{m}/"} for m, v in MAATREGELEN.items()]},
            {"per_provincie": [
                {"provincie": p.naam, "url": f"/provincie/{p.slug}/",
                 "gemeenten": [{"naam": g.naam, "url": f"/gemeente/{g.slug}/"} for g in self.per_provincie[p.id]]}
                for p in self.provincies if self.per_provincie[p.id]]})

    def alle_paginas(self):
        """Geeft (bestandspad binnen de exportmap, pagina)."""
        yield "gemeente-overzicht/index.json", self.gemeente_overzicht()
        for m in MAATREGELEN:
            yield f"maatregel/{m}.json", self.maatregel_hub(m)
        for p in self.provincies:
            yield f"provincie/{p.slug}.json", self.provincie_hub(p)
        for g in self.gemeenten:
            yield f"gemeente/{g.slug}.json", self.gemeente_hub(g)
            for m in MAATREGELEN:
                yield f"subcategorie/{m}/{g.slug}.json", self.subcategorie(g, m)


def _zonder_herhaling(*teksten: str) -> str:
    """Plak teksten aan elkaar; een zin die vrijwel al gezegd is, valt weg."""
    import re
    gezien: list[str] = []
    uit: list[str] = []
    for tekst in teksten:
        for zin in re.split(r"(?<=\.)\s+", tekst or ""):
            kern = re.sub(r"\W|weer", "", zin.lower())
            if kern and not any(kern in g or g in kern for g in gezien):
                gezien.append(kern)
                uit.append(zin)
    return " ".join(uit)
