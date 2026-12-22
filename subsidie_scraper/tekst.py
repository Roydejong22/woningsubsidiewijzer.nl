"""Kleine teksthulpjes die op meerdere plekken nodig zijn."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import date, datetime
from zoneinfo import ZoneInfo


def vandaag() -> date:
    return datetime.now(ZoneInfo("Europe/Amsterdam")).date()


def slugify(naam: str) -> str:
    ascii_naam = unicodedata.normalize("NFKD", naam).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_naam.lower()).strip("-")


def sha256(tekst: str) -> str:
    return hashlib.sha256(tekst.encode("utf-8")).hexdigest()


def normaliseer_wit(tekst: str) -> str:
    """Alleen witruimte (ook harde spaties) samenvoegen en onzichtbare tekens weghalen."""
    return re.sub(r"\s+", " ", re.sub("[\u00ad\u200b\ufeff]", "", tekst)).strip()


def euro(bedrag: float) -> str:
    """5000 -> '€ 5.000'; 5.25 -> '€ 5,25'."""
    if float(bedrag).is_integer():
        return "€ " + f"{int(bedrag):,}".replace(",", ".")
    return "€ " + f"{bedrag:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


_MAANDEN = ("januari februari maart april mei juni juli augustus september "
            "oktober november december").split()


def datum_nl(d: date) -> str:
    return f"{d.day} {_MAANDEN[d.month - 1]} {d.year}"


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_ONDERTEKENING = re.compile(
    r"^(aldus\s+(vastgesteld|besloten|gedaan|ondertekend)|ondertekening$)", re.I)
_NIEUW_DEEL = re.compile(r"^(artikel|bijlage|toelichting|hoofdstuk|paragraaf|nota)\b", re.I)


def _naamregel(regel: str) -> bool:
    """Kan dit een naam, functie of dagtekening zijn? Regels met bedragen nooit."""
    if len(regel) > 120 or _NIEUW_DEEL.match(regel):
        return False
    return not re.search(r"[\d€%]", regel) or any(m in regel.lower() for m in _MAANDEN)


def verwijder_persoonsgegevens(tekst: str) -> str:
    """Haal e-mailadressen en ondertekenblokken (namen van bestuurders) weg."""
    uit, overslaan = [], 0
    for regel in EMAIL.sub("[e-mailadres]", tekst).split("\n"):
        kaal = regel.strip()
        if _ONDERTEKENING.match(kaal) and len(kaal) < 300:
            overslaan = 10
            uit.append("[ondertekening verwijderd]")
        elif overslaan and _naamregel(kaal):
            overslaan -= 1
        else:
            overslaan = 0
            uit.append(regel)
    return "\n".join(uit)
