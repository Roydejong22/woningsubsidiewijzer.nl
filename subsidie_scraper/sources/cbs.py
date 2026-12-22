"""Officiële gemeentelijst van CBS ("Gebieden in Nederland {jaar}", OData v4)."""
from __future__ import annotations

import json
from dataclasses import dataclass

from subsidie_scraper.http import HttpClient

BASIS = "https://datasets.cbs.nl/odata/v1/CBS"


@dataclass(frozen=True)
class CbsGemeente:
    code: str
    naam: str
    provincie: str


def gemeentelijst(http: HttpClient, jaar: int) -> list[CbsGemeente]:
    titel = f"Gebieden in Nederland {jaar}"
    data = json.loads(http.get_text(f"{BASIS}/Datasets", {"$filter": f"Title eq '{titel}'"}))
    if not data["value"]:
        raise RuntimeError(f"CBS heeft geen tabel '{titel}'")
    tabel = data["value"][0]["Identifier"]

    waarden: dict[str, dict[str, str]] = {}
    url: str | None = f"{BASIS}/{tabel}/Observations"
    params: dict[str, str] | None = {
        "$filter": "Measure eq 'GM000C_1' or Measure eq 'PV0002'"}
    while url:
        pagina = json.loads(http.get_text(url, params))
        for o in pagina["value"]:
            waarden.setdefault(o["RegioS"].strip(), {})[o["Measure"]] = o["StringValue"].strip()
        url, params = pagina.get("@odata.nextLink"), None

    lijst = [CbsGemeente(code, w["GM000C_1"], w["PV0002"]) for code, w in waarden.items()]
    # Een half antwoord mag nooit tot het 'opheffen' van gemeenten leiden.
    if len(lijst) < 300 or len({g.provincie for g in lijst}) != 12:
        raise RuntimeError(f"Onverwachte CBS-lijst: {len(lijst)} gemeenten")
    return sorted(lijst, key=lambda g: g.code)
