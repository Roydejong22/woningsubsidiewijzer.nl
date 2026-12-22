from datetime import date

import httpx
import pytest
from shapely.geometry import box

from subsidie_scraper.http import HttpClient, RobotsVerbod
from subsidie_scraper.sources.bekendmakingen import lees_zoekresultaat as lees_bekendmakingen
from subsidie_scraper.sources.cvdr import (bouw_query, is_plafondbesluit, lees_zoekresultaat, reden_overslaan,
                                           schoon_xml, xml_naar_tekst)
from subsidie_scraper.sources.namen import zelfde_organisatie
from subsidie_scraper.sources.pdok import Gebied, buurgemeenten, herindelingen
from subsidie_scraper.tekst import verwijder_persoonsgegevens
from tests.conftest import fixture_tekst

DAG = date(2026, 12, 20)


def _record(id_, van, tot="", ingetrokken=""):
    return (f"<record><identifier>{id_}</identifier><title>T</title><creator>Utrecht</creator>"
            f"<inwerkingtredingDatum>{van}</inwerkingtredingDatum>"
            f"<uitwerkingtredingDatum>{tot}</uitwerkingtredingDatum>"
            f"<intrekkingRegeling>{ingetrokken}</intrekkingRegeling></record>")


def test_einddatum_is_exclusief_en_mag_ontbreken():
    xml = ("<r><numberOfRecords>4</numberOfRecords>" + _record("CVDR1_2", "2026-01-01")
           + _record("CVDR2_1", "2026-01-01", "2026-12-20")
           + _record("CVDR3_1", "2026-01-01", "2026-12-21")
           + _record("CVDR4_1", "2026-01-01", "", "2026-06-01") + "</r>")
    totaal, gelezen, rij = lees_zoekresultaat(xml)
    assert (totaal, gelezen) == (4, 4)
    assert [r.cvdr_id for r in rij if r.geldt_op(DAG)] == ["CVDR1", "CVDR3"]
    assert rij[0].versie == 2 and rij[2].geldig_tot == DAG


def test_query_sluit_regelingen_zonder_einddatum_niet_uit():
    q = bouw_query("Bergen (NH)", "Gemeente", DAG)
    assert 'NOT (overheidrg.uitwerkingtredingDatum<="2026-12-20")' in q and 'creator="Bergen"' in q


def test_namen():
    assert zelfde_organisatie("Utrecht", "Utrecht (Utr)")
    assert zelfde_organisatie("Hengelo (OV)", "Hengelo (O)")
    assert zelfde_organisatie("Fryslân", "Fryslân")
    assert zelfde_organisatie("Bergen (LI)", "Bergen (L)")
    assert not zelfde_organisatie("Bergen (LI)", "Bergen (NH)")
    assert not zelfde_organisatie("Bergen (LI)", "Bergen")
    assert not zelfde_organisatie("Bergen (NH)", "Bergen op Zoom")


def test_fixtures_leveren_schone_tekst():
    for naam in ("woning_isoleren", "monument_lening", "maatschappelijk_vastgoed"):
        tekst = fixture_tekst(naam)
        assert tekst.startswith("Nadere regel") and "@" not in tekst and len(tekst) > 5000


def test_stop_formaat_en_ondertekening():
    xml = ("<L xmlns:t='urn:t'><RegelingVersie><RegelingMetadata>meta</RegelingMetadata>"
           "<t:Artikel><t:Kop><t:Label>Artikel</t:Label><t:Nummer>1</t:Nummer></t:Kop>"
           "<t:Al>Subsidie van € 500.</t:Al></t:Artikel>"
           "<t:Sluiting><t:Al>J. Jansen</t:Al></t:Sluiting></RegelingVersie></L>")
    assert xml_naar_tekst(xml) == "Artikel 1\nSubsidie van € 500."
    assert "Jansen" not in schoon_xml(xml)


def test_ondertekenblok_weg_maar_bedragen_blijven():
    t = verwijder_persoonsgegevens("Aldus vastgesteld op 3 mei 2026\nDe secretaris,\nJ. Jansen\n"
                                   "€ 500 per woning\nArtikel 2")
    assert "Jansen" not in t and "€ 500 per woning" in t and "Artikel 2" in t


def test_plafondbesluit():
    assert is_plafondbesluit("Subsidiestaat 2026 gemeente Utrecht")
    assert not is_plafondbesluit("Subsidieregeling isolatie en subsidieplafond 2026")


def test_voorfilter():
    assert reden_overslaan("Mandaatbesluit isolatiesubsidie", "subsidie isolatie")
    assert reden_overslaan("Subsidieregeling sport", "subsidie voor isolatie")
    assert reden_overslaan("Subsidie verduurzaming maatschappelijk vastgoed", "subsidie isolatie")
    assert reden_overslaan("Subsidie natuurvriendelijk isoleren", "") is None
    assert reden_overslaan("Regeling cultuurhistorie en monumenten", "subsidie monument") is None
    assert reden_overslaan("Nadere regel subsidie woning isoleren", "") is None
    assert reden_overslaan("Algemene regels", "x" * 900 + " subsidie voor een warmtepomp") is None


def test_bekendmaking_met_cvdr_koppeling_wordt_overgeslagen():
    def rec(id_, cvdr):
        return (f"<record><identifier>{id_}</identifier><title>Subsidieplafond isolatie 2026</title>"
                f"<creator>Utrecht</creator><betreftRegeling>{cvdr}</betreftRegeling></record>")
    xml = f"<r><numberOfRecords>2</numberOfRecords>{rec('gmb-1', '')}{rec('gmb-2', 'CVDR1_1')}</r>"
    assert [b.id for b in lees_bekendmakingen(xml, "Utrecht")[2]] == ["gmb-1"]


def test_buren_en_herindelingen():
    def g(code, naam, x0, x1):
        return Gebied(code, naam, box(x0, 0, x1, 10_000))
    nu = {"GM1": g("GM1", "A", 0, 10_000), "GM2": g("GM2", "B", 10_000, 30_000),
          "GM3": g("GM3", "C", 40_000, 50_000)}
    buren = buurgemeenten(nu, minimum=2)
    assert [(b["cbs_code"], b["soort"]) for b in buren["GM1"]] == [("GM2", "grens"), ("GM3", "nabij")]
    oud = {2018: {"GM8": g("GM8", "Oud", 12_000, 20_000), "GM9": g("GM9", "Verdeeld", 4_000, 14_000),
                  "GM1": g("GM1", "Oude A", 0, 4_000)}}
    uit = {h.oude_naam: h for h in herindelingen(oud, nu)}
    assert uit["Oud"].nieuwe_code == "GM2" and not uit["Oud"].gesplitst
    assert uit["Verdeeld"].nieuwe_code == "GM1" and uit["Verdeeld"].gesplitst
    assert uit["Oude A"].nieuwe_code == "GM1"


# -- HTTP ------------------------------------------------------------------
def _client(settings, handler):
    slaap: list[float] = []
    return HttpClient(settings, httpx.MockTransport(handler), slaap.append), slaap


def test_robots_retry_tempo_en_cache(settings):
    gezien = []

    def handler(req):
        gezien.append(req.url.path)
        assert "test@example.org" in req.headers["user-agent"]
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /geheim\nCrawl-delay: 3")
        return httpx.Response(503 if gezien.count("/a") == 1 else 200, text="inhoud")

    http, slaap = _client(settings, handler)
    assert http.get_text("https://x.nl/a") == "inhoud"
    assert http.get_text("https://x.nl/a") == "inhoud"  # uit de cache
    assert gezien == ["/robots.txt", "/a", "/a"]
    assert any(s > 2.5 for s in slaap)  # crawl-delay van de site
    with pytest.raises(RobotsVerbod):
        http.get_text("https://x.nl/geheim/1")


def test_sru_uitzondering_is_uit_te_zetten(settings):
    def handler(req):
        robots = req.url.path == "/robots.txt"
        return httpx.Response(200, text="User-agent: *\nDisallow: /" if robots else "ok")
    http, _ = _client(settings, handler)
    sru = "https://zoekservice.overheid.nl/sru/Search"
    assert http.get_text(sru, {"q": "1"}) == "ok"
    with pytest.raises(RobotsVerbod):  # de uitzondering geldt alleen voor het exacte API-pad
        http.get_text("https://zoekservice.overheid.nl/anders")
    settings.sru_api_toestaan = False
    with pytest.raises(RobotsVerbod):
        http.get_text(sru, {"q": "2"})


def test_redirect_naar_verboden_domein(settings):
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /" if req.url.host == "b.nl" else "")
        return httpx.Response(302, headers={"location": "https://b.nl/x"})
    http, _ = _client(settings, handler)
    with pytest.raises(RobotsVerbod):
        http.get_text("https://a.nl/x")
