"""Koppelt organisatienamen uit CVDR/Gemeenteblad aan onze gemeenten.

CBS schrijft "Bergen (LI)", CVDR "Bergen (L)", en "Utrecht (Utr)" is hetzelfde als "Utrecht".
"""
from __future__ import annotations

import re
import unicodedata

_PROVINCIE_CODE = {
    "l": "li", "li": "li", "lb": "li", "nh": "nh", "zh": "zh", "o": "ov", "ov": "ov",
    "z": "ze", "ze": "ze", "zld": "ze", "utr": "ut", "ut": "ut", "gld": "ge", "ge": "ge",
    "gr": "gr", "nb": "nb", "dr": "dr", "fr": "fr", "fl": "fl",
}


def splits_naam(naam: str) -> tuple[str, str | None]:
    """'Bergen (L.)' -> ('bergen', 'li')."""
    m = re.fullmatch(r"(.*?)\s*(?:\(([^)]*)\))?\s*", naam)
    if not m:
        return naam.lower(), None
    basis = unicodedata.normalize("NFKD", m[1]).encode("ascii", "ignore").decode().lower()
    basis = re.sub(r"[^a-z0-9]+", " ", basis).strip()
    code = re.sub(r"[^a-z]", "", (m[2] or "").lower())
    return basis, _PROVINCIE_CODE.get(code)


def zoeknaam(naam: str) -> str:
    """Naam zonder toevoeging; de zoekdienst matcht daar ruim op, wij filteren daarna zelf."""
    return re.sub(r"\s*\([^)]*\)", "", naam).strip()


def zelfde_organisatie(gezocht: str, gevonden: str) -> bool:
    (b1, p1), (b2, p2) = splits_naam(gezocht), splits_naam(gevonden)
    if b1 != b2:
        return False
    # Van 'Bergen' zijn er twee: daar moet de toevoeging echt kloppen.
    return p1 is None or p1 == p2 or (p2 is None and b1 != "bergen")
