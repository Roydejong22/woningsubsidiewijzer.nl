from __future__ import annotations

from typing import Any

from config.settings import MAATREGELEN
from subsidie_scraper.db.models import Gemeente


def bouw_redirects(gemeenten: list[Gemeente]) -> list[dict[str, Any]]:
    """301's van oude gemeentenamen en aliassen naar de huidige slug."""
    bestaand = {g.slug for g in gemeenten}
    uit = []
    for g in gemeenten:
        for a in g.aliassen:
            if a["slug"] in bestaand:
                continue
            for pad in ("gemeente", *MAATREGELEN):
                uit.append({"van": f"/{pad}/{a['slug']}/", "naar": f"/{pad}/{g.slug}/", "status": 301,
                            "reden": a["reden"], "gesplitst": a["gesplitst"]})
    return uit
