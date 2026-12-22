"""De stappen achter de CLI: gemeenten bijwerken, scrapen, extraheren en rapporteren."""
from __future__ import annotations

import json
import logging
import re
from collections import Counter
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from config.settings import Settings
from subsidie_scraper.db.models import (Brondocument, Gemeente, Provincie, Regeling, Run,
                                        Wijziging, nu)
from subsidie_scraper.extract.citation_check import controleer_aanvulling, controleer_regeling
from subsidie_scraper.extract.llm import ExtractieFout, Extractor, StopExtractie, TijdelijkeFout
from subsidie_scraper.extract.schemas import Aanvulling, BekendmakingExtractie, RegelingExtractie
from subsidie_scraper.http import HttpClient
from subsidie_scraper.sources import bekendmakingen, cbs, cvdr, pdok, rvo
from subsidie_scraper.sources.namen import zoeknaam
from subsidie_scraper.tekst import sha256, slugify, vandaag

log = logging.getLogger(__name__)


# -- hulpjes --------------------------------------------------------------
def start_run(db: Session, commando: str) -> Run:
    run = Run(commando=commando, aantallen={}, fouten=[], checkpoint=[])
    db.add(run)
    db.commit()
    return run


def tel(run: Run, **erbij: int) -> None:
    c = Counter(run.aantallen)
    c.update(erbij)
    run.aantallen = dict(c)


def fout(run: Run, tekst: str) -> None:
    log.error(tekst)
    run.fouten = [*run.fouten, tekst]


def _str(w: Any) -> str | None:
    if w is None:
        return None
    return json.dumps(w, ensure_ascii=False, sort_keys=True) if isinstance(w, (list, dict)) else str(w)


def zet(db: Session, r: Regeling, **waarden: Any) -> bool:
    """Wijzig velden en schrijf elk verschil naar het wijzigingslog."""
    gewijzigd = False
    for veld, nieuw in waarden.items():
        oud = getattr(r, veld)
        if oud == nieuw:
            continue
        setattr(r, veld, nieuw)
        db.add(Wijziging(regeling_id=r.id, veld=veld, oud=_str(oud), nieuw=_str(nieuw)))
        gewijzigd = True
    if gewijzigd:
        r.gewijzigd = nu()
    return gewijzigd


def bepaal_status(r: Regeling, dag: date) -> str:
    """Alleen 'open' als een gecontroleerde deadline dat aantoont; anders 'onbekend'."""
    if r.geldig_tot and r.geldig_tot < dag:
        return "verlopen"
    if r.budget_op:
        return "budget_op"
    if (r.deadline and r.deadline < dag) or (r.startdatum and r.startdatum > dag):
        return "gesloten"
    return "open" if r.deadline else "onbekend"


def werk_statussen_bij(db: Session, run: Run, dag: date | None = None) -> None:
    dag = dag or vandaag()
    for r in db.scalars(select(Regeling).where(Regeling.niveau != "landelijk",
                                               Regeling.status != "verlopen")):
        nieuw = bepaal_status(r, dag)
        if zet(db, r, status=nieuw) and nieuw == "verlopen":
            tel(run, regelingen_verlopen=1)


# -- gemeenten ------------------------------------------------------------
def sync_gemeenten(db: Session, http: HttpClient, s: Settings, run: Run, dag: date | None = None) -> None:
    jaar = (dag or vandaag()).year
    lijst = cbs.gemeentelijst(http, jaar)
    huidig = pdok.grenzen(http, jaar)
    if ontbreekt := {g.code for g in lijst} - set(huidig):
        raise RuntimeError(f"PDOK mist grenzen voor {sorted(ontbreekt)}")
    huidig = {g.code: huidig[g.code] for g in lijst}
    for g in lijst:  # de CBS-naam is leidend
        huidig[g.code].naam = g.naam
    historie = {j: pdok.grenzen(http, j) for j in range(pdok.EERSTE_JAAR, jaar)}

    overrides = json.loads(s.overrides_pad.read_text(encoding="utf-8"))
    # 'Rijswijk (ZH)' wordt 'Rijswijk'; alleen bij dubbele namen (Bergen) blijft de toevoeging.
    # CBS wijzigt die toevoegingen soms, en dan zouden anders ook de URL's veranderen.
    hoe_vaak = Counter(zoeknaam(g.naam) for g in lijst)
    namen = {g.code: overrides.get(g.code, {}).get("weergavenaam")
             or (zoeknaam(g.naam) if hoe_vaak[zoeknaam(g.naam)] == 1 else g.naam) for g in lijst}
    slugs = {c: slugify(n) for c, n in namen.items()}
    if len(set(slugs.values())) != len(slugs):
        raise RuntimeError("Dubbele gemeenteslugs")

    aliassen: dict[str, dict[str, dict]] = {c: {} for c in namen}

    def alias(code: str, naam: str, reden: str, gesplitst: bool = False) -> None:
        slug = slugify(naam)
        # Een alias mag nooit de pagina van een bestaande gemeente overschrijven.
        if slug not in slugs.values() and not any(slug in a for a in aliassen.values()):
            aliassen[code][slug] = {"naam": naam, "slug": slug, "reden": reden, "gesplitst": gesplitst}

    for code, o in overrides.items():
        if code in aliassen:
            for naam in o.get("aliassen", []):
                alias(code, naam, "andere naam")
    # Nieuwste eerst: bestaat een oude naam dubbel, dan wint de recentste.
    for h in sorted(pdok.herindelingen(historie, huidig), key=lambda h: -h.jaar):
        alias(h.nieuwe_code, h.oude_naam, f"herindeling of naamswijziging na {h.jaar}", h.gesplitst)

    provincies = {p.naam: p for p in db.scalars(select(Provincie))}
    for naam in sorted({g.provincie for g in lijst}):
        if naam not in provincies:
            provincies[naam] = Provincie(naam=naam, slug=slugify(naam))
            db.add(provincies[naam])
    db.flush()

    buren = pdok.buurgemeenten(huidig)
    bestaand = {g.cbs_code: g for g in db.scalars(select(Gemeente))}
    for g in lijst:
        midden = huidig[g.code].vorm.centroid
        rij = bestaand.get(g.code)
        if rij is None:
            rij = Gemeente(cbs_code=g.code)
            db.add(rij)
            tel(run, gemeenten_nieuw=1)
        rij.naam, rij.officiele_naam, rij.slug = namen[g.code], g.naam, slugs[g.code]
        rij.provincie_id = provincies[g.provincie].id
        rij.aliassen = list(aliassen[g.code].values())
        rij.buurgemeenten = buren[g.code]
        rij.x, rij.y, rij.actief = round(midden.x, 1), round(midden.y, 1), True
    for code, rij in bestaand.items():
        if code not in namen and rij.actief:
            rij.actief = False
            tel(run, gemeenten_opgeheven=1)
    tel(run, gemeenten=len(lijst), aliassen=sum(map(len, aliassen.values())))
    db.commit()


# -- scrapen --------------------------------------------------------------
def scrape_organisatie(db: Session, http: HttpClient, run: Run, org: Gemeente | Provincie,
                       dag: date) -> None:
    """Haal alle geldige kandidaten van één gemeente of provincie op."""
    is_gemeente = isinstance(org, Gemeente)
    niveau = "gemeente" if is_gemeente else "provincie"
    naam = org.officiele_naam if is_gemeente else org.naam
    eigen = {"gemeente_id": org.id if is_gemeente else None,
             "provincie_id": None if is_gemeente else org.id}
    eigenaar = (Brondocument.gemeente_id == org.id) if is_gemeente else (Brondocument.provincie_id == org.id)
    fouten = 0

    records = cvdr.zoek(http, naam, "Gemeente" if is_gemeente else "Provincie", dag)
    for rec in records:
        try:
            tekst = cvdr.haal_tekst(http, rec)
        except Exception as e:
            fouten += 1
            fout(run, f"{naam}: {rec.cvdr_id} ophalen mislukt: {e}")
            continue
        soort = "bekendmaking" if cvdr.is_plafondbesluit(rec.titel) else "cvdr"
        bewaar_document(db, run, soort, rec.cvdr_id, niveau, eigen, rec.titel, rec.bron_url, tekst,
                        versie=rec.versie, vanaf=rec.geldig_vanaf, tot=rec.geldig_tot,
                        overgeslagen=cvdr.reden_overslaan(rec.titel, tekst))

    for b in bekendmakingen.zoek(http, naam, niveau, dag):
        try:
            tekst = bekendmakingen.haal_tekst(http, b)
        except Exception as e:
            fouten += 1
            fout(run, f"{naam}: {b.id} ophalen mislukt: {e}")
            continue
        bewaar_document(db, run, "bekendmaking", b.id, niveau, eigen, b.titel, b.bron_url, tekst, vanaf=b.datum)

    # Wat eerder gold maar nu niet meer in de resultaten zit, is ingetrokken of vervallen.
    gevonden = {r.cvdr_id for r in records}
    for doc in db.scalars(select(Brondocument).where(eigenaar, Brondocument.soort == "cvdr")):
        if doc.extern_id in gevonden:
            continue
        for r in db.scalars(select(Regeling).where(Regeling.brondocument_id == doc.id,
                                                   Regeling.status != "verlopen")):
            zet(db, r, status="verlopen", geldig_tot=min(r.geldig_tot or dag, dag - timedelta(days=1)))
            tel(run, regelingen_verlopen=1)

    tel(run, documenten=len(records))
    if not fouten:
        org.laatst_gescraped = nu()


def bewaar_document(db: Session, run: Run, soort: str, extern_id: str, niveau: str,
                    eigen: dict[str, int | None], titel: str, url: str, tekst: str, *,
                    versie: int | None = None, vanaf: date | None = None, tot: date | None = None,
                    overgeslagen: str | None = None) -> Brondocument:
    doc = db.scalar(select(Brondocument).where(Brondocument.extern_id == extern_id))
    hash_ = sha256(tekst)
    if doc is None:
        doc = Brondocument(soort=soort, extern_id=extern_id, niveau=niveau, **eigen)
        db.add(doc)
        tel(run, documenten_nieuw=1)
    elif doc.brontekst_hash != hash_:
        tel(run, documenten_gewijzigd=1)
    doc.soort, doc.titel, doc.bron_url, doc.versie = soort, titel, url, versie
    doc.geldig_vanaf, doc.geldig_tot = vanaf, tot
    doc.brontekst, doc.brontekst_hash, doc.overgeslagen = tekst, hash_, overgeslagen
    doc.laatst_gecontroleerd = nu()
    db.flush()
    for r in db.scalars(select(Regeling).where(Regeling.brondocument_id == doc.id)):
        r.laatst_gecontroleerd = nu()
        if doc.geextraheerd_hash == hash_:  # zelfde tekst: metadata mag direct mee
            zet(db, r, geldig_vanaf=vanaf, geldig_tot=tot, bron_url=url, titel=titel)
            if r.status == "verlopen" and r.maatregel in _maatregelen(doc):
                zet(db, r, status=bepaal_status(r, vandaag()))
    return doc


def _maatregelen(doc: Brondocument) -> set[str]:
    return {m["maatregel"] for m in (doc.extractie or {}).get("maatregelen", [])}


def scrape(db: Session, http: HttpClient, s: Settings, run: Run, gemeenten: list[Gemeente],
           provincies: list[Provincie]) -> None:
    dag = vandaag()
    sync_landelijk(db, http, s, run, dag)
    db.commit()
    taken: list[tuple[str, Gemeente | Provincie]] = []
    for p in provincies:  # batches per provincie
        taken.append((f"PV:{p.slug}", p))
        taken += [(g.cbs_code, g) for g in gemeenten if g.provincie_id == p.id]
    klaar = set(run.checkpoint)
    for i, (sleutel, org) in enumerate(taken, 1):
        if sleutel in klaar:
            continue
        log.info("[%d/%d] %s", i, len(taken), org.naam)
        try:
            scrape_organisatie(db, http, run, org, dag)
        except Exception as e:
            db.rollback()
            log.debug("details", exc_info=True)
            fout(run, f"{org.naam}: {e}")
            db.commit()
            continue  # niet in het checkpoint: een hervatte run probeert dit opnieuw
        run.checkpoint = [*run.checkpoint, sleutel]
        tel(run, organisaties=1)
        db.commit()
    werk_statussen_bij(db, run, dag)
    db.commit()


def sync_landelijk(db: Session, http: HttpClient | None, s: Settings, run: Run, dag: date) -> None:
    """Zet landelijk.json in de database. Met http ook de citaten op rvo.nl controleren."""
    landelijk = rvo.laad(s.landelijk_pad)
    controle = rvo.controleer(http, landelijk, dag, s.landelijk_max_dagen) if http else {}
    for lr in landelijk.regelingen:
        v = lr.actief(dag) or lr.komend(dag) or lr.versies[-1]
        hash_ = sha256(lr.model_dump_json())
        r = db.scalar(select(Regeling).where(Regeling.sleutel == lr.id))
        if r is None:
            r = Regeling(sleutel=lr.id, niveau="landelijk", maatregel=lr.maatregel, titel=lr.titel,
                         bron_url=lr.bron_url, is_particulier=True)
            db.add(r)
            db.flush()
            tel(run, regelingen_nieuw=1)
        gewijzigd = r.brontekst_hash is not None and r.brontekst_hash != hash_
        eenheden = {t.eenheid for t in v.tarieven}
        zet(db, r, titel=lr.titel, bron_url=lr.bron_url, doelgroep=lr.doelgroep,
            voorwaarden=lr.voorwaarden, bedrag_type="per_m2" if eenheden == {"m2"} else "onbekend",
            maximum=v.maximum, stapelen=lr.stapelen.waarde, startdatum=v.aanvragen_vanaf,
            geldig_vanaf=v.geldig_vanaf, geldig_tot=v.geldig_tot, budget_op=v.budget_op,
            status=v.status(dag), citaten={t.omschrijving: t.citaat for t in v.tarieven},
            confidence=1.0, brontekst_hash=hash_)
        if gewijzigd:
            tel(run, regelingen_gewijzigd=1)
        if http:
            redenen = "; ".join(controle[lr.id]) or None
            if redenen != r.review_reden:  # een goedgekeurde, gelijke melding komt niet terug
                zet(db, r, needs_review=bool(redenen), review_reden=redenen)
            r.laatst_gecontroleerd = nu()


# -- extractie ------------------------------------------------------------
def te_extraheren(soort: str = "cvdr"):
    return select(Brondocument).where(
        Brondocument.soort == soort, Brondocument.overgeslagen.is_(None),
        or_(Brondocument.geextraheerd_hash.is_(None),
            Brondocument.geextraheerd_hash != Brondocument.brontekst_hash)).order_by(Brondocument.id)


def schat_kosten(db: Session, s: Settings) -> dict[str, float]:
    docs = [*db.scalars(te_extraheren()), *db.scalars(te_extraheren("bekendmaking"))]
    tokens_in = sum(len(d.brontekst) for d in docs) / 3 + 2000 * len(docs)
    tokens_uit = 3000 * len(docs)
    return {"documenten": len(docs), "tokens_in": tokens_in, "tokens_uit": tokens_uit,
            "kosten": (tokens_in * s.prijs_input + tokens_uit * s.prijs_output) / 1e6}


def verwerk_regeling(db: Session, run: Run, s: Settings, doc: Brondocument,
                     ruw: RegelingExtractie, dag: date) -> list[Regeling]:
    """Controleer de extractie en maak of wijzig één rij per maatregel."""
    e, redenen = controleer_regeling(ruw, doc.brontekst)
    if e.confidence < s.min_confidence:
        redenen.append(f"lage zekerheid ({e.confidence:.2f})")
    if e.is_particulier and not e.maatregelen:
        redenen.append("voor particulieren, maar geen maatregel herkend")
    rijen = []
    for m in e.maatregelen:
        sleutel = f"{doc.extern_id}:{m.maatregel}"
        r = db.scalar(select(Regeling).where(Regeling.sleutel == sleutel))
        nieuw = r is None
        if r is None:
            r = Regeling(sleutel=sleutel, brondocument_id=doc.id, niveau=doc.niveau,
                         gemeente_id=doc.gemeente_id, provincie_id=doc.provincie_id,
                         cvdr_id=doc.extern_id, maatregel=m.maatregel, titel=doc.titel,
                         bron_url=doc.bron_url)
            db.add(r)
            db.flush()
        citaten = {"bedrag": m.bedrag_citaat, "maximum": m.maximum_citaat,
                   "startdatum": e.startdatum_citaat, "deadline": e.deadline_citaat,
                   "subsidieplafond": e.subsidieplafond_citaat, "stapelen": e.stapelen_citaat}
        waarden: dict[str, Any] = dict(
            titel=doc.titel, bron_url=doc.bron_url, doelgroep=list(dict.fromkeys(e.doelgroep)),
            is_particulier=e.is_particulier, bedrag_type=m.bedrag_type, bedrag=m.bedrag,
            maximum=m.maximum, voorwaarden=e.voorwaarden, startdatum=e.startdatum,
            deadline=e.deadline, subsidieplafond=e.subsidieplafond, stapelen=e.stapelen,
            budget_op=False, geldig_vanaf=doc.geldig_vanaf, geldig_tot=doc.geldig_tot,
            brontekst_hash=doc.brontekst_hash, citaten={k: v for k, v in citaten.items() if v},
            confidence=e.confidence, onzeker_over=e.onzeker_over,
            needs_review=bool(redenen), review_reden="; ".join(redenen) or None)
        if nieuw:
            for k, v in waarden.items():
                setattr(r, k, v)
            r.status = bepaal_status(r, dag)
            tel(run, regelingen_nieuw=1)
        elif zet(db, r, **waarden):
            tel(run, regelingen_gewijzigd=1)
        zet(db, r, status=bepaal_status(r, dag))
        r.laatst_gecontroleerd = doc.laatst_gecontroleerd
        rijen.append(r)
    namen = {m.maatregel for m in e.maatregelen}
    for r in db.scalars(select(Regeling).where(Regeling.brondocument_id == doc.id)):
        if r.maatregel not in namen and r.status != "verlopen":
            zet(db, r, status="verlopen")
            tel(run, regelingen_verlopen=1)
    doc.extractie = e.model_dump(mode="json")
    # Zonder maatregel ontstaat er geen regeling-rij; bewaar de twijfel dan op het document.
    doc.extractie_fout = "; ".join(redenen) if redenen and not rijen else None
    doc.geextraheerd_hash = doc.brontekst_hash
    return rijen


def pas_bekendmaking_toe(db: Session, run: Run, doc: Brondocument, e: Aanvulling, dag: date) -> None:
    """Vul een regeling aan. De koppeling is een inschatting, dus altijd met review."""
    for r in db.scalars(select(Regeling).where(Regeling.cvdr_id == e.cvdr_id, Regeling.status != "verlopen")):
        nieuw: dict[str, Any] = {v: getattr(e, v) for v in ("startdatum", "deadline", "subsidieplafond")
                                 if getattr(e, v) is not None and getattr(e, v) != getattr(r, v)}
        if e.budget_op and not r.budget_op:
            nieuw["budget_op"] = True
        if not nieuw:
            continue
        citaten = dict(r.citaten)
        for v in nieuw:
            citaten[v] = getattr(e, f"{v}_citaat")
            citaten[f"{v}_bron"] = doc.bron_url
        reden = f"{', '.join(nieuw)} aangevuld uit {doc.bron_url}"
        zet(db, r, **nieuw, citaten=citaten, needs_review=True,
            review_reden="; ".join(x for x in (r.review_reden if r.needs_review else None, reden) if x))
        zet(db, r, status=bepaal_status(r, dag))
        tel(run, regelingen_gewijzigd=1)


def geldt_voor_jaar(titel: str, jaar: int) -> bool:
    """'Subsidiestaat 2027' geldt nog niet in 2026. Zonder jaartal in de titel: altijd."""
    jaren = [int(j) for j in re.findall(r"\b20\d\d\b", titel)]
    return not jaren or min(jaren) <= jaar <= max(jaren)


def extraheer(db: Session, s: Settings, run: Run, extractor: Extractor, limiet: int | None = None) -> str | None:
    """Lees documenten uit. Geeft de reden terug als het voortijdig stopte.

    Elk document wordt apart opgeslagen: een volgende `extract` gaat vanzelf verder.
    """
    gestopt = None
    try:
        _extraheer(db, s, run, extractor, limiet)
    except StopExtractie as e:
        db.rollback()
        gestopt = str(e)
        log.warning("Extractie gestopt: %s", gestopt)
    tel(run, tokens_in=extractor.tokens_in, tokens_uit=extractor.tokens_uit)
    werk_statussen_bij(db, run)
    db.commit()
    return gestopt


def _extraheer(db: Session, s: Settings, run: Run, extractor: Extractor, limiet: int | None) -> None:
    dag, over = vandaag(), limiet if limiet is not None else 10**9
    geraakt: set[str] = set()
    storingen: list[str] = []

    def probeer(doc: Brondocument, actie) -> bool:
        try:
            actie()
        except ExtractieFout as e:
            db.rollback()
            doc.extractie_fout = str(e)
            fout(run, f"{doc.extern_id}: {e}")
        except TijdelijkeFout as e:
            db.rollback()
            fout(run, f"{doc.extern_id}: volgende keer opnieuw: {e}")
            storingen.append(doc.extern_id)
            db.commit()
            if len(storingen) >= 3:
                raise StopExtractie("drie storingen achter elkaar") from e
            return False
        else:
            storingen.clear()
            tel(run, geextraheerd=1)
            db.commit()
            return True
        db.commit()
        return False

    # Regelingen die al in de titel over een maatregel gaan eerst: raakt de gebruikslimiet
    # op, dan zijn de belangrijkste binnen. Daarna per gemeente, zodat pagina's compleet raken.
    docs = sorted(db.scalars(te_extraheren()), key=lambda d: (
        not cvdr.is_kernregeling(d.titel), d.niveau != "provincie", d.provincie_id or d.gemeente_id, d.id))[:over]
    for i, doc in enumerate(docs, 1):
        log.info("[%d/%d] %s", i, len(docs), doc.titel[:90])
        org = db.get(Gemeente, doc.gemeente_id) if doc.gemeente_id else db.get(Provincie, doc.provincie_id)

        def actie(doc=doc, org=org) -> None:
            verwerk_regeling(db, run, s, doc, extractor.regeling(doc.titel, org.naam, doc.brontekst), dag)
        if probeer(doc, actie):
            geraakt.add(doc.extern_id)
    over -= len(docs)

    # Bekendmakingen pas daarna: dan zijn de regelingen waar ze over gaan bekend.
    nieuw_verwerkt: set[int] = set()
    wachtrij = [d for d in db.scalars(te_extraheren("bekendmaking")) if geldt_voor_jaar(d.titel, dag.year)]
    for doc in wachtrij[:max(0, over)]:
        kandidaten = {d.extern_id: d.titel for d in db.scalars(select(Brondocument).where(
            Brondocument.soort == "cvdr",
            Brondocument.gemeente_id == doc.gemeente_id if doc.gemeente_id
            else Brondocument.provincie_id == doc.provincie_id,
            Brondocument.id.in_(select(Regeling.brondocument_id).where(Regeling.status != "verlopen"))))}

        def actie(doc=doc, kandidaten=kandidaten) -> None:
            if kandidaten:
                uit = extractor.bekendmaking(doc.titel, doc.brontekst, kandidaten)
                for i, ruw in enumerate(uit.aanvullingen):
                    uit.aanvullingen[i], redenen = controleer_aanvulling(ruw, doc.brontekst)
                    for reden in redenen:
                        log.warning("%s: %s", doc.extern_id, reden)
                    pas_bekendmaking_toe(db, run, doc, uit.aanvullingen[i], dag)
                doc.extractie = uit.model_dump(mode="json")
                doc.geextraheerd_hash = doc.brontekst_hash
            doc.extractie_fout = None
        if probeer(doc, actie):
            nieuw_verwerkt.add(doc.id)

    # Een opnieuw uitgelezen regeling verliest eerdere aanvullingen: pas die weer toe.
    for doc in db.scalars(select(Brondocument).where(Brondocument.soort == "bekendmaking",
                                                     Brondocument.extractie.is_not(None))).all():
        if doc.id in nieuw_verwerkt or not geldt_voor_jaar(doc.titel, dag.year):
            continue
        for a in BekendmakingExtractie.model_validate(doc.extractie).aanvullingen:
            if a.cvdr_id in geraakt:
                pas_bekendmaking_toe(db, run, doc, a, dag)
    db.commit()


# -- rapport --------------------------------------------------------------
def rapport(db: Session, run: Run) -> dict[str, Any]:
    a = run.aantallen
    export = db.scalar(select(Run).where(Run.commando.like("export%"), Run.einde.is_not(None))
                       .order_by(Run.id.desc()).limit(1))
    return {
        "run": run.id, "commando": run.commando, "start": run.start, "einde": run.einde,
        "gemeenten": db.scalar(select(func.count()).select_from(Gemeente).where(Gemeente.actief)),
        "paginas": (run.aantallen.get("paginas") or (export.aantallen.get("paginas") if export else None) or {}),
        "regelingen_nieuw": a.get("regelingen_nieuw", 0),
        "regelingen_gewijzigd": a.get("regelingen_gewijzigd", 0),
        "regelingen_verlopen": a.get("regelingen_verlopen", 0),
        "te_extraheren": db.scalar(select(func.count()).select_from(te_extraheren().subquery())),
        "review": db.scalar(select(func.count()).select_from(Regeling).where(
            Regeling.needs_review, Regeling.status != "verlopen")),
        "fouten": len(run.fouten), "details": a, "foutmeldingen": run.fouten,
    }


def vind_hervatbaar(db: Session, commando: str, dagen: int) -> Run | None:
    """Laatste onafgemaakte run met hetzelfde bereik."""
    run = db.scalar(select(Run).where(Run.commando == commando).order_by(Run.id.desc()).limit(1))
    if run and run.einde is None and run.start > nu() - timedelta(days=dagen):
        return run
    return None


def sluit_run(db: Session, run: Run) -> None:
    run.einde = nu()
    db.commit()
