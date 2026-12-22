"""Gemeentegrenzen via PDOK (CBS gebiedsindelingen): buurgemeenten en herindelingen."""
from __future__ import annotations

import json
from dataclasses import dataclass

from shapely import STRtree
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from subsidie_scraper.http import HttpClient

URL = ("https://api.pdok.nl/cbs/gebiedsindelingen/ogc/v1/collections/"
       "gemeente_gegeneraliseerd/items")
RD = "http://www.opengis.net/def/crs/EPSG/0/28992"
EERSTE_JAAR = 2016  # oudste jaargang in deze dataset


@dataclass
class Gebied:
    code: str
    naam: str
    vorm: BaseGeometry


def grenzen(http: HttpClient, jaar: int) -> dict[str, Gebied]:
    uit: dict[str, Gebied] = {}
    url: str | None = URL
    params: dict[str, str] | None = {"f": "json", "limit": "1000", "jaarcode": str(jaar), "crs": RD}
    while url:
        # Grenzen van een jaargang veranderen vrijwel nooit meer.
        data = json.loads(http.get_text(url, params, max_uren=24 * 30))
        for f in data["features"]:
            p = f["properties"]
            if p["statcode"].startswith("GM") and f["geometry"]:
                vorm = shape(f["geometry"])
                uit[p["statcode"]] = Gebied(p["statcode"], p["statnaam"],
                                            vorm if vorm.is_valid else vorm.buffer(0))
        url = next((link["href"] for link in data["links"] if link["rel"] == "next"), None)
        params = None
    return uit


def buurgemeenten(gebieden: dict[str, Gebied], minimum: int = 5) -> dict[str, list[dict]]:
    """Aangrenzende gemeenten (langste grens eerst), aangevuld tot 5 met de dichtstbijzijnde."""
    codes = sorted(gebieden)
    vormen = [gebieden[c].vorm for c in codes]
    boom = STRtree(vormen)
    midden = [v.centroid for v in vormen]
    uit: dict[str, list[dict]] = {}
    for i, code in enumerate(codes):
        rand = vormen[i].buffer(25)  # vangt afrondingsverschillen tussen grenzen op
        grens = []
        for j in boom.query(rand, predicate="intersects"):
            if j == i:
                continue
            lengte = vormen[j].boundary.intersection(rand).length
            if lengte > 200:  # een enkel hoekpunt telt niet als buur
                grens.append((lengte, int(j)))
        rij = [(j, "grens") for _, j in sorted(grens, reverse=True)]
        al = {j for j, _ in rij} | {i}
        rest = sorted((midden[i].distance(midden[j]), j) for j in range(len(codes)) if j not in al)
        rij += [(j, "nabij") for _, j in rest[:max(0, minimum - len(rij))]]
        uit[code] = [{"cbs_code": codes[j], "soort": soort,
                      "afstand_km": round(midden[i].distance(midden[j]) / 1000, 1)}
                     for j, soort in rij]
    return uit


@dataclass(frozen=True)
class Herindeling:
    oude_naam: str
    nieuwe_code: str
    gesplitst: bool  # het oude gebied is over meerdere gemeenten verdeeld
    jaar: int        # laatste jaar waarin de oude naam bestond


def herindelingen(per_jaar: dict[int, dict[str, Gebied]], huidig: dict[str, Gebied]) -> list[Herindeling]:
    """Koppel verdwenen gemeenten aan de huidige gemeente met de grootste overlap."""
    laatste: dict[tuple[str, str], tuple[int, Gebied]] = {}
    for jaar in sorted(per_jaar):
        for g in per_jaar[jaar].values():
            laatste[(g.code, g.naam)] = (jaar, g)
    codes = list(huidig)
    boom = STRtree([huidig[c].vorm for c in codes])
    uit = []
    for (code, naam), (jaar, g) in sorted(laatste.items()):
        if code in huidig:
            if huidig[code].naam != naam:
                uit.append(Herindeling(naam, code, False, jaar))
            continue
        delen = sorted(((g.vorm.intersection(huidig[codes[j]].vorm).area, codes[j])
                        for j in boom.query(g.vorm)), reverse=True)
        if delen and delen[0][0] > 0:
            uit.append(Herindeling(naam, delen[0][1], delen[0][0] / g.vorm.area < 0.9, jaar))
    return uit
