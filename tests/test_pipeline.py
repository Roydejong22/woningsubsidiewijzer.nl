from datetime import date

import httpx
import pytest
import typer
from sqlalchemy import select

from subsidie_scraper import pipeline
from subsidie_scraper.cli import lees_correctie
from subsidie_scraper.db.models import Brondocument, Gemeente, Regeling, Wijziging
from subsidie_scraper.extract.llm import ExtractieFout, StopExtractie, TijdelijkeFout
from subsidie_scraper.extract.schemas import Aanvulling, BekendmakingExtractie
from subsidie_scraper.sources.cvdr import CvdrRecord
from tests.conftest import DAG, extractie, maak_document


class NepExtractor:
    tokens_in = tokens_uit = 0

    def __init__(self, antwoord):
        self.antwoord, self.aantal = antwoord, 0

    def regeling(self, *_):
        self.aantal += 1
        if isinstance(self.antwoord, Exception):
            raise self.antwoord
        return self.antwoord


@pytest.fixture(autouse=True)
def vaste_dag(monkeypatch):
    monkeypatch.setattr(pipeline, "vandaag", lambda: DAG)


def test_llm_alleen_bij_nieuwe_of_gewijzigde_tekst(db, settings, run, land):
    doc = maak_document(db, land["utrecht"])
    nep = NepExtractor(extractie())
    pipeline.extraheer(db, settings, run, nep)
    pipeline.extraheer(db, settings, run, nep)
    assert nep.aantal == 1
    r = db.scalar(select(Regeling))
    assert (r.maximum, r.status, r.needs_review) == (1500, "open", False)

    doc.brontekst += "\nnieuw artikel"
    doc.brontekst_hash = "anders"
    db.commit()
    nep.antwoord = extractie(deadline=None, deadline_citaat=None)
    pipeline.extraheer(db, settings, run, nep)
    assert nep.aantal == 2 and r.deadline is None and r.status == "onbekend"
    log = {w.veld: (w.oud, w.nieuw) for w in db.scalars(select(Wijziging))}
    assert log["deadline"] == ("2027-12-31", None) and log["status"] == ("open", "onbekend")


def test_fout_citaat_en_lage_zekerheid_gaan_naar_review(db, settings, run, land):
    maak_document(db, land["utrecht"])
    fout = extractie(confidence=0.4, deadline=date(2029, 1, 1))
    pipeline.extraheer(db, settings, run, NepExtractor(fout))
    r = db.scalar(select(Regeling))
    assert r.needs_review and r.deadline is None
    assert "deadline" in r.review_reden and "lage zekerheid" in r.review_reden


def test_extractiefout_blijft_openstaan(db, settings, run, land):
    doc = maak_document(db, land["utrecht"])
    pipeline.extraheer(db, settings, run, NepExtractor(ExtractieFout("refusal")))
    assert doc.geextraheerd_hash is None and "refusal" in doc.extractie_fout and run.fouten


def test_limiet_stopt_netjes_en_gaat_later_verder(db, settings, run, land):
    for i in ("CVDR1", "CVDR2", "CVDR3"):
        maak_document(db, land["utrecht"], extern_id=i)

    class Beperkt(NepExtractor):
        def regeling(self, *a):
            if self.aantal == 1:
                raise StopExtractie("Gebruikslimiet bereikt")
            return super().regeling(*a)

    assert "limiet" in pipeline.extraheer(db, settings, run, Beperkt(extractie()))
    assert len(db.scalars(select(Regeling)).all()) == 1
    nep = NepExtractor(extractie())
    assert pipeline.extraheer(db, settings, run, nep) is None and nep.aantal == 2


def test_drie_storingen_achter_elkaar_stoppen(db, settings, run, land):
    for i in range(5):
        maak_document(db, land["utrecht"], extern_id=f"CVDR{i}")
    nep = NepExtractor(TijdelijkeFout("netwerk"))
    assert pipeline.extraheer(db, settings, run, nep) and nep.aantal == 3


def test_kernregelingen_gaan_voor(db, settings, run, land):
    titels = []
    maak_document(db, land["utrecht"], extern_id="CVDR1").titel = "Algemene subsidieverordening"
    maak_document(db, land["utrecht"], extern_id="CVDR2").titel = "Subsidieregeling isolatie"
    db.commit()

    class Nep(NepExtractor):
        def regeling(self, titel, *a):
            titels.append(titel)
            return super().regeling()
    pipeline.extraheer(db, settings, run, Nep(extractie()), limiet=1)
    assert titels == ["Subsidieregeling isolatie"]


def test_verdwenen_regeling_wordt_verlopen_en_niet_verwijderd(db, settings, run, land, monkeypatch):
    maak_document(db, land["utrecht"])
    pipeline.extraheer(db, settings, run, NepExtractor(extractie()))
    monkeypatch.setattr(pipeline.cvdr, "zoek", lambda *a: [])
    monkeypatch.setattr(pipeline.bekendmakingen, "zoek", lambda *a: [])
    pipeline.scrape_organisatie(db, None, run, land["utrecht"], DAG)
    r = db.scalar(select(Regeling))
    assert r.status == "verlopen" and r.geldig_tot < DAG
    assert run.aantallen["regelingen_verlopen"] == 1


def test_hervatten_slaat_klare_gemeenten_over(db, settings, run, land, monkeypatch):
    bezocht = []

    def nep(db_, http, run_, org, dag):
        bezocht.append(org.slug)
        if isinstance(org, Gemeente) and org.slug == "utrecht" and len(bezocht) == 3:
            raise RuntimeError("storing")

    monkeypatch.setattr(pipeline, "sync_landelijk", lambda *a: None)
    monkeypatch.setattr(pipeline, "scrape_organisatie", nep)
    gem, prov = [land["de-bilt"], land["utrecht"]], [land["utrecht"].provincie]
    pipeline.scrape(db, None, settings, run, gem, prov)
    assert bezocht == ["utrecht", "de-bilt", "utrecht"] and len(run.fouten) == 1
    assert pipeline.vind_hervatbaar(db, "test", 7) is run
    pipeline.scrape(db, None, settings, run, gem, prov)
    assert bezocht[3:] == ["utrecht"]  # alleen de mislukte
    pipeline.sluit_run(db, run)
    assert pipeline.vind_hervatbaar(db, "test", 7) is None


def test_mislukte_download_telt_niet_als_nagelopen(db, settings, run, land, monkeypatch):
    land["utrecht"].laatst_gescraped = None
    rec = CvdrRecord("CVDR1", 1, "Subsidie isolatie", "Utrecht", date(2026, 2, 13), None, None, "x", "y")

    def stuk(*a):
        raise httpx.ConnectError("weg")

    monkeypatch.setattr(pipeline.cvdr, "zoek", lambda *a: [rec])
    monkeypatch.setattr(pipeline.cvdr, "haal_tekst", stuk)
    monkeypatch.setattr(pipeline.bekendmakingen, "zoek", lambda *a: [])
    pipeline.scrape_organisatie(db, None, run, land["utrecht"], DAG)
    assert land["utrecht"].laatst_gescraped is None and run.fouten


def test_bekendmaking_vult_aan_met_review(db, settings, run, land):
    maak_document(db, land["utrecht"])
    pipeline.extraheer(db, settings, run, NepExtractor(extractie()))
    b = Brondocument(soort="bekendmaking", extern_id="gmb-1", niveau="gemeente",
                     gemeente_id=land["utrecht"].id, titel="Plafond", bron_url="https://zoek/gmb-1",
                     brontekst="x", brontekst_hash="x")
    e = Aanvulling(
        cvdr_id="CVDR735066", startdatum=None, startdatum_citaat=None, deadline=None,
        deadline_citaat=None, subsidieplafond=None, subsidieplafond_citaat=None,
        budget_op=True, budget_op_citaat="het plafond is bereikt")
    pipeline.pas_bekendmaking_toe(db, run, b, e, DAG)
    r = db.scalar(select(Regeling))
    assert r.status == "budget_op" and r.needs_review
    assert r.citaten["budget_op_bron"] == "https://zoek/gmb-1"


def test_subsidiestaat_vult_meerdere_regelingen_aan(db, settings, run, land):
    maak_document(db, land["utrecht"])
    staat = maak_document(db, land["utrecht"], extern_id="CVDR9")
    volgend = maak_document(db, land["utrecht"], extern_id="CVDR10")
    staat.soort = volgend.soort = "bekendmaking"
    staat.titel, volgend.titel = "Subsidiestaat 2027", "Subsidiestaat 2028"
    staat.brontekst = "Subsidie woning isoleren: € 2.000.000"
    db.commit()

    class Nep(NepExtractor):
        titels: list[str] = []

        def bekendmaking(self, titel, tekst, kandidaten):
            self.titels.append(titel)
            assert list(kandidaten) == ["CVDR735066"]
            return BekendmakingExtractie(aanvullingen=[Aanvulling(
                cvdr_id="CVDR735066", startdatum=None, startdatum_citaat=None, deadline=None,
                deadline_citaat=None, subsidieplafond=2_000_000,
                subsidieplafond_citaat="Subsidie woning isoleren: € 2.000.000",
                budget_op=True, budget_op_citaat="verzonnen citaat")])

    nep = Nep(extractie())
    pipeline.extraheer(db, settings, run, nep)
    r = db.scalar(select(Regeling))
    assert nep.titels == ["Subsidiestaat 2027"]  # die van volgend jaar wacht
    assert r.subsidieplafond == 2_000_000 and r.needs_review
    assert r.budget_op is False  # citaat klopte niet


@pytest.mark.parametrize("velden, status", [
    ({}, "onbekend"),
    ({"deadline": date(2027, 3, 1)}, "open"),
    ({"deadline": date(2027, 1, 1)}, "gesloten"),
    ({"startdatum": date(2027, 3, 1)}, "gesloten"),
    ({"geldig_tot": date(2027, 1, 31)}, "verlopen"),
    ({"geldig_tot": DAG, "deadline": DAG}, "open"),
    ({"budget_op": True, "deadline": date(2027, 3, 1)}, "budget_op"),
])
def test_status(velden, status):
    assert pipeline.bepaal_status(Regeling(**velden), DAG) == status


def test_correcties():
    assert lees_correctie("maximum=1500.50") == ("maximum", 1500.5)
    assert lees_correctie("deadline=2027-12-31") == ("deadline", date(2027, 12, 31))
    assert lees_correctie("deadline=") == ("deadline", None)
    for fout in ("titel=x", "bedrag_type=gratis", "maximum=veel", "maximum"):
        with pytest.raises(typer.BadParameter):
            lees_correctie(fout)
