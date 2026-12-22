import json
from datetime import date

import pytest
from sqlalchemy import select

from config.settings import MAATREGELEN
from subsidie_scraper import pipeline
from subsidie_scraper.db.models import Regeling
from subsidie_scraper.export.pages import Site
from subsidie_scraper.export.schrijven import exporteer
from subsidie_scraper.sources import rvo
from tests.conftest import DAG, extractie, maak_document


@pytest.fixture
def gevuld(db, settings, run, land):
    doc = maak_document(db, land["utrecht"])
    pipeline.sync_landelijk(db, None, settings, run, DAG)
    pipeline.verwerk_regeling(db, run, settings, doc, extractie(), DAG)
    db.commit()
    return land


def lees(settings, pad):
    return json.loads((settings.export_dir / pad).read_text(encoding="utf-8"))


def gemeentelijke(db) -> Regeling:
    return db.scalar(select(Regeling).where(Regeling.niveau == "gemeente"))


def test_elke_gemeente_krijgt_alle_paginas(db, settings, gevuld):
    aantallen = exporteer(db, settings, DAG)
    m = lees(settings, "pages_manifest.json")["paginas"]
    assert len(m) == sum(aantallen.values()) == 3 * 7 + 2 + 6 + 1
    urls = {p["url"] for p in m}
    assert {"/gemeente/", "/isolatie/", "/provincie/utrecht/", "/gemeente/de-bilt/",
            "/thuisbatterij/eemsdelta/"} <= urls
    for p in m:
        pagina = lees(settings, p["bestand"])
        assert pagina["meta_title"] and len(pagina["meta_description"]) <= 170
        assert pagina["breadcrumbs"][-1]["url"] == p["url"]


def test_lokale_pagina_met_stapelberekening(db, settings, gevuld):
    exporteer(db, settings, DAG)
    p = lees(settings, "subcategorie/isolatie/utrecht.json")
    assert p["meta_title"] == "Isolatiesubsidie gemeente Utrecht (2027)"
    assert "€ 1.500" in p["meta_description"]
    assert (p["content_kwaliteit"], p["index"]) == ("lokaal", True)
    assert p["inhoud"]["stapelberekening"]["totaal"] == 1500 + 3442.5
    assert p["laatst_gecontroleerd"] == "2026-12-20"  # de oudste controle telt


@pytest.mark.parametrize("anders", [
    {"stapelen": "onbekend"}, {"stapelen": "nee"}, {"status": "onbekend"},
    {"maximum": None, "bedrag_type": "per_m2"}, {"bedrag_type": "lening"}])
def test_niet_stapelen_zonder_zekerheid(db, settings, gevuld, anders):
    for veld, waarde in anders.items():
        setattr(gemeentelijke(db), veld, waarde)
    db.flush()
    p = Site(db, settings, DAG).subcategorie(gevuld["utrecht"], "isolatie")
    assert p["inhoud"]["stapelberekening"] is None


def test_zonder_gemeentesubsidie(db, settings, gevuld):
    p = Site(db, settings, DAG).subcategorie(gevuld["de-bilt"], "isolatie")
    assert p["meta_description"].startswith(
        "Geen gemeentesubsidie, wel landelijke ISDE tot € 3.442,50")
    assert (p["content_kwaliteit"], p["index"]) == ("alleen_landelijk", False)
    assert p["inhoud"]["dichtstbijzijnde_met_subsidie"][0]["naam"] == "Utrecht"


def test_groningen_krijgt_geen_isde_voor_isolatie(db, settings, gevuld):
    s = Site(db, settings, DAG)
    p = s.subcategorie(gevuld["eemsdelta"], "isolatie")
    assert p["inhoud"]["landelijk"]["beschikbaar"] is False
    assert p["inhoud"]["status"] == "geen_regeling" and "tot €" not in p["meta_description"]
    warmtepomp = s.subcategorie(gevuld["eemsdelta"], "warmtepomp")
    assert warmtepomp["inhoud"]["status"] == "alleen_landelijk"


def test_item_in_review_toont_geen_bedrag(db, settings, gevuld):
    gemeentelijke(db).needs_review = True
    db.flush()
    p = Site(db, settings, DAG).subcategorie(gevuld["utrecht"], "isolatie")
    assert p["inhoud"]["gemeentelijk"] == [] and p["inhoud"]["in_controle"]
    assert p["inhoud"]["status"] == "onbekend" and p["index"] is False
    assert "1.500" not in json.dumps(p, default=str)
    assert "Geen gemeentesubsidie" not in p["meta_description"]


def test_niet_nagelopen_gemeente_claimt_niets(db, settings, gevuld):
    gevuld["de-bilt"].laatst_gescraped = None
    db.flush()
    s = Site(db, settings, DAG)
    p = s.subcategorie(gevuld["de-bilt"], "isolatie")
    assert p["inhoud"]["status"] == "onbekend"
    assert "Geen gemeentesubsidie" not in p["meta_description"]
    assert s.gemeente_hub(gevuld["de-bilt"])["index"] is False


def test_isde_met_lege_pot_verwijst_naar_nieuwe_bedragen(db, settings, gevuld):
    isde = Site(db, settings, date(2026, 12, 20)).isde(gevuld["de-bilt"], "kozijnen-glas")
    assert isde["status"] == "budget_op" and isde["aanvragen_vanaf"] == date(2027, 1, 5)
    assert isde["maximum"] == 55 * 45
    voor_opening = date(2027, 1, 3)
    versie = rvo.laad(settings.landelijk_pad).regelingen[0].actief(voor_opening)
    assert versie.status(voor_opening) == "gesloten"


def test_sitemap_redirects_en_wijzigingsdatum(db, settings, gevuld):
    exporteer(db, settings, DAG)
    kaart = (settings.export_dir / "sitemap.xml").read_text(encoding="utf-8")
    assert "/isolatie/utrecht/" in kaart and "/isolatie/de-bilt/" not in kaart
    r = {x["van"]: x["naar"] for x in lees(settings, "redirects.json")}
    assert r["/warmtepomp/delfzijl/"] == "/warmtepomp/eemsdelta/" and len(r) == 1 + len(MAATREGELEN)

    # Alleen een echte wijziging past de datum aan.
    gemeentelijke(db).maximum = 1400
    db.flush()
    exporteer(db, settings, date(2027, 2, 2))
    m = {p["url"]: p["laatst_gewijzigd"] for p in lees(settings, "pages_manifest.json")["paginas"]}
    assert m["/isolatie/utrecht/"] == "2027-02-02" and m["/warmtepomp/de-bilt/"] == "2027-02-01"


def test_opgeheven_gemeente_verdwijnt_uit_export(db, settings, gevuld):
    exporteer(db, settings, DAG)
    eigen = settings.export_dir / "notitie.txt"
    eigen.write_text("van mij")
    gevuld["de-bilt"].actief = False
    db.flush()
    exporteer(db, settings, DAG)
    assert not (settings.export_dir / "gemeente/de-bilt.json").exists() and eigen.exists()
