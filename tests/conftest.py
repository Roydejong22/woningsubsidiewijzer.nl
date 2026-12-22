from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest

from config.settings import Settings
from subsidie_scraper.db.models import Brondocument, Gemeente, Provincie, Run
from subsidie_scraper.db.sessie import open_db
from subsidie_scraper.extract.schemas import MaatregelBedrag, RegelingExtractie
from subsidie_scraper.sources.cvdr import xml_naar_tekst
from subsidie_scraper.tekst import sha256

FIXTURES = Path(__file__).parent / "fixtures"
DAG = date(2027, 2, 1)  # ISDE is dan open


def fixture_tekst(naam: str) -> str:
    return xml_naar_tekst((FIXTURES / f"{naam}.xml").read_text(encoding="utf-8"))


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(_env_file=None, contact_email="test@example.org", data_dir=tmp_path / "data",
                    export_dir=tmp_path / "export", anthropic_model="claude-opus-5-5",
                    database_url=f"sqlite:///{(tmp_path / 't.db').as_posix()}")


@pytest.fixture
def db(settings):
    with open_db(settings)() as sessie:
        yield sessie


@pytest.fixture
def run(db) -> Run:
    r = Run(commando="test", aantallen={}, fouten=[], checkpoint=[])
    db.add(r)
    db.commit()
    return r


@pytest.fixture
def land(db):
    """Twee provincies met drie volledig nagelopen gemeenten."""
    nu = datetime(2027, 1, 30)
    ut = Provincie(naam="Utrecht", slug="utrecht", laatst_gescraped=nu)
    gr = Provincie(naam="Groningen", slug="groningen", laatst_gescraped=nu)
    db.add_all([ut, gr])
    db.flush()

    def gem(naam, code, prov, x, buren, aliassen=()):
        g = Gemeente(naam=naam, officiele_naam=naam, slug=naam.lower().replace(" ", "-"), cbs_code=code,
                     provincie_id=prov.id, x=x, y=0, actief=True, laatst_gescraped=nu,
                     aliassen=list(aliassen),
                     buurgemeenten=[{"cbs_code": b, "soort": "grens", "afstand_km": 1} for b in buren])
        db.add(g)
        return g

    delfzijl = {"naam": "Delfzijl", "slug": "delfzijl", "reden": "herindeling", "gesplitst": False}
    uit = {"utrecht": gem("Utrecht", "GM0344", ut, 0, ["GM0310"]),
           "de-bilt": gem("De Bilt", "GM0310", ut, 8000, ["GM0344"]),
           "eemsdelta": gem("Eemsdelta", "GM1979", gr, 200000, [], [delfzijl])}
    db.commit()
    return uit


def maak_document(db, gemeente: Gemeente, fixture: str = "woning_isoleren",
                  extern_id: str = "CVDR735066") -> Brondocument:
    tekst = fixture_tekst(fixture)
    d = Brondocument(soort="cvdr", extern_id=extern_id, versie=1, niveau="gemeente",
                     gemeente_id=gemeente.id,
                     titel="Nadere regel subsidie woning isoleren gemeente Utrecht",
                     bron_url=f"https://lokaleregelgeving.overheid.nl/{extern_id}/1",
                     geldig_vanaf=date(2026, 2, 13), brontekst=tekst, brontekst_hash=sha256(tekst))
    db.add(d)
    db.commit()
    return d


MAX_CITAAT = "met een maximum van € 1.500 voor twee energiebesparende isolatiemaatregelen"


def extractie(**anders) -> RegelingExtractie:
    """Een juiste extractie van tests/fixtures/woning_isoleren.xml."""
    basis = dict(
        is_particulier=True, doelgroep=["eigenaar-bewoner"],
        maatregelen=[MaatregelBedrag(maatregel="isolatie", bedrag_type="vast", bedrag=750,
                                     bedrag_citaat="maximaal € 750 per energiebesparende isolatiemaatregel",
                                     maximum=1500, maximum_citaat=MAX_CITAAT)],
        voorwaarden=["U woont zelf in de woning.", "De WOZ-waarde is lager dan € 563.000."],
        startdatum=None, startdatum_citaat=None, deadline=date(2027, 12, 31),
        deadline_citaat="totdat het budget is uitgeput of uiterlijk tot 31 december 2027",
        subsidieplafond=None, subsidieplafond_citaat=None, stapelen="ja",
        stapelen_citaat="De subsidie is extra aan te wenden naast eventueel het gebruik van "
                        "landelijk beschikbare subsidies",
        confidence=0.9, onzeker_over=None)
    return RegelingExtractie.model_validate(basis | anders)
