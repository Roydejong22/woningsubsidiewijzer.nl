from datetime import date

import pytest

from subsidie_scraper.extract.citation_check import (citaat_in_bron, controleer_regeling, datums,
                                                     getallen)
from subsidie_scraper.extract.schemas import MaatregelBedrag
from tests.conftest import MAX_CITAAT, extractie, fixture_tekst

BRON = fixture_tekst("woning_isoleren")


def test_juiste_extractie_blijft_heel():
    e, redenen = controleer_regeling(extractie(), BRON)
    assert redenen == []
    assert e.maatregelen[0].maximum == 1500
    assert e.deadline == date(2027, 12, 31) and e.stapelen == "ja"


def _maatregel(**anders):
    basis = dict(maatregel="isolatie", bedrag_type="vast", bedrag=None, bedrag_citaat=None,
                 maximum=1500, maximum_citaat=MAX_CITAAT)
    return [MaatregelBedrag(**(basis | anders))]


@pytest.mark.parametrize("anders, fragment", [
    ({"maximum_citaat": "met een maximum van € 1.500 per woning"}, "niet letterlijk"),  # verzonnen
    ({"maximum": 5000}, "bedrag staat niet"),  # echt citaat, ander bedrag
    ({"maximum_citaat": None}, "ontbreekt"),
    ({"maximum": 2, "maximum_citaat": "twee energiebesparende isolatiemaatregelen"}, "bedrag staat niet"),
    ({"maximum": 13, "maximum_citaat": "beslissen binnen 13 weken over de aanvraag"}, "geen eurobedrag"),
])
def test_onbewezen_bedrag_verdwijnt(anders, fragment):
    e, redenen = controleer_regeling(extractie(maatregelen=_maatregel(**anders)), BRON)
    assert e.maatregelen[0].maximum is None and e.maatregelen[0].maximum_citaat is None
    assert fragment in redenen[0]


def test_verkeerde_datum_verdwijnt():
    e, redenen = controleer_regeling(extractie(deadline=date(2028, 12, 31)), BRON)
    assert e.deadline is None and "datum staat niet" in redenen[0]


def test_voorwaarde_met_onbekend_getal_verdwijnt():
    e, redenen = controleer_regeling(
        extractie(voorwaarden=["U woont er zelf.", "Uw inkomen is lager dan € 41.234."]), BRON)
    assert e.voorwaarden == ["U woont er zelf."] and "41234" in redenen[0]


def test_stapelen_zonder_bewijs_wordt_onbekend():
    e, redenen = controleer_regeling(extractie(stapelen_citaat="Combineren mag altijd"), BRON)
    assert e.stapelen == "onbekend" and redenen


def test_witruimte_mag_verschillen_maar_woorden_niet():
    assert citaat_in_bron("maximaal\n €\u00a0750  per", "wordt maximaal € 750 per maatregel")
    assert not citaat_in_bron("maximaal € 750 voor", "wordt maximaal € 750 per maatregel")


@pytest.mark.parametrize("tekst, verwacht", [
    ("€ 1.500,-", {1500}), ("€1.500,50", {1500.5}), ("€ 2,5 miljoen", {2_500_000}),
    ("€ 1.000.000", {1_000_000}), ("€ 5,25 per m2", {5.25}), ("30%", {30}), ("€15000", {15000}),
])
def test_getallen(tekst, verwacht):
    assert verwacht <= getallen(tekst)


def test_deel_van_een_getal_telt_niet():
    assert 500 not in getallen("€ 1.500") and 15 not in getallen("€ 1500")


def test_datums():
    d = date(2026, 12, 31)
    assert d in datums("tot 31 december 2026") and d in datums("31-12-2026")
    assert not datums("31 december")
