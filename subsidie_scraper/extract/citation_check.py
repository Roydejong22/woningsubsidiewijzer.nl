"""Controleert in code of citaten echt in de bron staan en het bedrag/de datum bevatten."""
from __future__ import annotations

import re
from datetime import date

from subsidie_scraper.extract.schemas import Aanvulling, RegelingExtractie
from subsidie_scraper.tekst import normaliseer_wit

_GETAL = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)(?!\d)"
                    r"(?:\s*(miljoen|miljard|duizend)\b)?", re.I)
_MAAL = {"duizend": 1e3, "miljoen": 1e6, "miljard": 1e9}
_MAANDEN = {m: i for i, m in enumerate(
    "januari februari maart april mei juni juli augustus september oktober november december"
    .split(), 1)}
_DATUM_TEKST = re.compile(rf"\b(\d{{1,2}})\s+({'|'.join(_MAANDEN)})\s+(\d{{4}})\b", re.I)
_DATUM_CIJFER = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b")
_DATUM_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def citaat_in_bron(citaat: str, bron: str) -> bool:
    c = normaliseer_wit(citaat)
    return len(c) >= 4 and c in normaliseer_wit(bron)


def getallen(tekst: str) -> set[float]:
    """Nederlandse getallen: '1.500,50' -> 1500.5, '€ 2,5 miljoen' -> 2500000."""
    uit = set()
    for ruw, maal in _GETAL.findall(normaliseer_wit(tekst)):
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", ruw):
            ruw = ruw.replace(".", "")
        uit.add(round(float(ruw.replace(",", ".")) * _MAAL.get(maal.lower(), 1), 2))
    return uit


def bedrag_in_citaat(bedrag: float, citaat: str) -> bool:
    return round(bedrag, 2) in getallen(citaat)


def datums(tekst: str) -> set[date]:
    t, uit = normaliseer_wit(tekst), set()
    ruw = [(int(j), _MAANDEN[m.lower()], int(d)) for d, m, j in _DATUM_TEKST.findall(t)]
    ruw += [(int(j), int(m), int(d)) for d, m, j in _DATUM_CIJFER.findall(t)]
    ruw += [(int(j), int(m), int(d)) for j, m, d in _DATUM_ISO.findall(t)]
    for delen in ruw:
        try:
            uit.add(date(*delen))
        except ValueError:
            pass
    return uit


def _keur(waarde: float | date, citaat: str | None, bron: str, procent: bool = False) -> str | None:
    """Reden van afkeuren, of None als het klopt."""
    if not citaat:
        return "citaat ontbreekt"
    if not citaat_in_bron(citaat, bron):
        return "citaat staat niet letterlijk in de bron"
    if isinstance(waarde, date):
        return None if waarde in datums(citaat) else "datum staat niet in het citaat"
    if not bedrag_in_citaat(waarde, citaat):
        return "bedrag staat niet in het citaat"
    if procent and not re.search(r"%|procent", citaat, re.I):
        return "citaat noemt geen percentage"
    if not procent and not re.search(r"€|\beuro\b|\beur\b", citaat, re.I):
        return "citaat noemt geen eurobedrag"
    return None


def _keur_velden(obj: RegelingExtractie | Aanvulling, velden: list[str], bron: str) -> list[str]:
    redenen = []
    for veld in velden:
        waarde = getattr(obj, veld)
        if waarde is None:
            setattr(obj, f"{veld}_citaat", None)
        elif fout := _keur(waarde, getattr(obj, f"{veld}_citaat"), bron):
            redenen.append(f"{veld} {waarde} verwijderd: {fout}")
            setattr(obj, veld, None)
            setattr(obj, f"{veld}_citaat", None)
    return redenen


def controleer_regeling(e: RegelingExtractie, bron: str) -> tuple[RegelingExtractie, list[str]]:
    """Geeft een opgeschoonde kopie en de redenen voor review. Leeg = alles klopt."""
    e = e.model_copy(deep=True)
    redenen = _keur_velden(e, ["startdatum", "deadline", "subsidieplafond"], bron)

    for m in e.maatregelen:
        for veld in ("bedrag", "maximum"):
            waarde = getattr(m, veld)
            if waarde is None:
                setattr(m, f"{veld}_citaat", None)
                continue
            procent = veld == "bedrag" and m.bedrag_type == "percentage"
            fout = _keur(waarde, getattr(m, f"{veld}_citaat"), bron, procent)
            if not fout and procent and not 0 < waarde <= 100:
                fout = "onmogelijk percentage"
            if fout:
                redenen.append(f"{m.maatregel}: {veld} {waarde:g} verwijderd: {fout}")
                setattr(m, veld, None)
                setattr(m, f"{veld}_citaat", None)
        if m.bedrag is not None and m.bedrag_type == "onbekend":
            redenen.append(f"{m.maatregel}: bedrag gevonden, maar het type is onbekend")

    if e.stapelen != "onbekend" and not (e.stapelen_citaat and citaat_in_bron(e.stapelen_citaat, bron)):
        redenen.append("stapelen op onbekend gezet: citaat staat niet in de bron")
        e.stapelen, e.stapelen_citaat = "onbekend", None

    # Voorwaarden zijn geparafraseerd, maar getallen erin moeten wel uit de bron komen.
    bekend, goed = getallen(bron), []
    for v in e.voorwaarden:
        if vreemd := getallen(v) - bekend:
            getal = ", ".join(f"{x:g}" for x in sorted(vreemd))
            redenen.append(f"voorwaarde verwijderd, getal {getal} staat niet in de bron")
        else:
            goed.append(v)
    e.voorwaarden = goed
    return e, redenen


def controleer_aanvulling(e: Aanvulling, bron: str) -> tuple[Aanvulling, list[str]]:
    e = e.model_copy(deep=True)
    redenen = _keur_velden(e, ["startdatum", "deadline", "subsidieplafond"], bron)
    if e.budget_op and not (e.budget_op_citaat and citaat_in_bron(e.budget_op_citaat, bron)):
        redenen.append("budget_op verwijderd: citaat staat niet in de bron")
        e.budget_op, e.budget_op_citaat = False, None
    return e, redenen
