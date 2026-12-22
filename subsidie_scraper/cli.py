"""Opdrachtregel: subsidie-scraper --help"""
from __future__ import annotations

import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from logging.handlers import RotatingFileHandler
from typing import Annotated, Any, Optional

import typer
from sqlalchemy import select
from sqlalchemy.orm import Session

from config.settings import Settings, get_settings
from subsidie_scraper import pipeline
from subsidie_scraper.db.models import Brondocument, Gemeente, Provincie, Regeling, Run
from subsidie_scraper.db.sessie import open_db
from subsidie_scraper.http import HttpClient
from subsidie_scraper.tekst import euro, vandaag

app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_show_locals=False,
                  help="Scraper en export voor de subsidie-directory.")


def _logging(s: Settings) -> None:
    s.data_dir.mkdir(parents=True, exist_ok=True)
    for stroom in (sys.stdout, sys.stderr):  # Windows-consoles staan vaak nog op cp1252
        if hasattr(stroom, "reconfigure"):
            stroom.reconfigure(encoding="utf-8", errors="replace")
    vorm = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    bestand = RotatingFileHandler(s.data_dir / "scraper.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
    console = logging.StreamHandler()
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()
    for h in (bestand, console):
        h.setFormatter(vorm)
        root.addHandler(h)
    for naam in ("httpx", "httpcore", "alembic", "anthropic"):
        logging.getLogger(naam).setLevel(logging.WARNING)


@contextmanager
def _db() -> Iterator[tuple[Session, Settings]]:
    s = get_settings()
    _logging(s)
    with open_db(s)() as db:
        yield db, s


@contextmanager
def _run(db: Session, commando: str, hervat: Run | None = None) -> Iterator[Run]:
    """Registreert de run. Breekt die af, dan blijft `einde` leeg en kan scrape hervatten."""
    run = hervat or pipeline.start_run(db, commando)
    run_id = run.id
    try:
        yield run
    except BaseException as e:
        db.rollback()
        run = db.get(Run, run_id)
        if run and not isinstance(e, KeyboardInterrupt):
            pipeline.fout(run, f"run afgebroken: {e}")
            db.commit()
        raise
    pipeline.sluit_run(db, run)
    _toon_rapport(db, run)


def _toon_rapport(db: Session, run: Run) -> None:
    r = pipeline.rapport(db, run)
    p = r["paginas"]
    regels = [
        ("Run", f"#{r['run']} {r['commando']}"),
        ("Start / einde", f"{r['start']:%Y-%m-%d %H:%M} / " + (f"{r['einde']:%Y-%m-%d %H:%M}" if r["einde"] else "niet afgerond")),
        ("Gemeenten", r["gemeenten"]),
        ("Pagina's lokaal", p.get("lokaal", 0)),
        ("Pagina's regionaal", p.get("regionaal", 0)),
        ("Pagina's alleen landelijk", p.get("alleen_landelijk", 0)),
        ("Regelingen nieuw", r["regelingen_nieuw"]),
        ("Regelingen gewijzigd", r["regelingen_gewijzigd"]),
        ("Regelingen verlopen", r["regelingen_verlopen"]),
        ("Wacht op extractie", r["te_extraheren"]),
        ("Items voor review", r["review"]),
        ("Fouten", r["fouten"]),
    ]
    typer.echo("\n=== Eindrapport ===")
    for naam, waarde in regels:
        typer.echo(f"{naam:<27}{waarde}")
    extra = {k: v for k, v in r["details"].items() if k != "paginas" and not k.startswith("regelingen_")}
    if extra:
        typer.echo("Details: " + ", ".join(f"{k}={v}" for k, v in sorted(extra.items())))
    for f in r["foutmeldingen"][:10]:
        typer.echo(f"  - {f}")
    if len(r["foutmeldingen"]) > 10:
        typer.echo(f"  ... en nog {len(r['foutmeldingen']) - 10}; zie data/scraper.log")


@app.command("sync-gemeenten")
def sync_gemeenten() -> None:
    """Gemeenten, provincies, aliassen en buurgemeenten bijwerken."""
    with _db() as (db, s), HttpClient(s) as http, _run(db, "sync-gemeenten") as run:
        pipeline.sync_gemeenten(db, http, s, run)


@app.command()
def scrape(
    gemeente: Annotated[Optional[str], typer.Option(help="Slug van één gemeente")] = None,
    provincie: Annotated[Optional[str], typer.Option(help="Slug van één provincie")] = None,
    alles: Annotated[bool, typer.Option("--all", help="Heel Nederland")] = False,
    opnieuw: Annotated[bool, typer.Option(help="Niet hervatten, maar vooraan beginnen")] = False,
) -> None:
    """Regelingen ophalen. Een afgebroken run met hetzelfde bereik gaat vanzelf verder."""
    if sum((gemeente is not None, provincie is not None, alles)) != 1:
        raise typer.BadParameter("Kies precies één van --gemeente, --provincie of --all")
    with _db() as (db, s):
        gemeenten = list(db.scalars(select(Gemeente).where(Gemeente.actief).order_by(Gemeente.slug)))
        provincies = list(db.scalars(select(Provincie).order_by(Provincie.slug)))
        if not gemeenten:
            raise SystemExit("Nog geen gemeenten in de database. Draai eerst: sync-gemeenten")
        if gemeente:
            gemeenten = [g for g in gemeenten if g.slug == gemeente]
            if not gemeenten:
                raise typer.BadParameter(f"Onbekende gemeente: {gemeente}")
            # De provincie hoort erbij: haar regelingen staan op dezelfde pagina's.
            provincies = [p for p in provincies if p.id == gemeenten[0].provincie_id]
        elif provincie:
            provincies = [p for p in provincies if p.slug == provincie]
            if not provincies:
                raise typer.BadParameter(f"Onbekende provincie: {provincie}")
        commando = "scrape " + (f"--gemeente {gemeente}" if gemeente else f"--provincie {provincie}" if provincie else "--all")
        hervat = None if opnieuw else pipeline.vind_hervatbaar(db, commando, s.hervat_dagen)
        if hervat:
            typer.echo(f"Run #{hervat.id} wordt hervat; {len(hervat.checkpoint)} organisaties zijn al klaar.")
        with HttpClient(s) as http, _run(db, commando, hervat) as run:
            pipeline.scrape(db, http, s, run, gemeenten, provincies)


@app.command()
def extract(
    limiet: Annotated[Optional[int], typer.Option(help="Maximaal aantal documenten")] = None,
    schatting: Annotated[bool, typer.Option("--schatting", help="Alleen aantallen en kosten tonen")] = False,
) -> None:
    """AI-extractie op nieuwe of gewijzigde regelingen."""
    with _db() as (db, s):
        if schatting:
            k = pipeline.schat_kosten(db, s)
            typer.echo(f"{k['documenten']} documenten, ruwweg {k['tokens_in'] / 1e6:.2f} mln tokens in en "
                       f"{k['tokens_uit'] / 1e6:.2f} mln uit.")
            if s.llm_backend == "api":
                typer.echo(f"Ongeveer ${k['kosten']:.2f} bij ${s.prijs_input:g}/${s.prijs_output:g} per miljoen tokens.")
            else:
                typer.echo(f"Ongeveer {k['documenten'] * 20 / 3600:.1f} uur rekentijd via Claude Code. Dit telt mee voor "
                           "de gebruikslimiet van je abonnement; bij de limiet stopt het en kun je later verder.")
            return
        from subsidie_scraper.extract.llm import StopExtractie, maak_extractor
        try:
            extractor = maak_extractor(s)
        except StopExtractie as e:
            raise SystemExit(str(e)) from None
        with _run(db, "extract") as run:
            gestopt = pipeline.extraheer(db, s, run, extractor, limiet)
        if gestopt:
            typer.echo(f"\nGestopt: {gestopt}\nAlles tot hier is opgeslagen. Draai later opnieuw `extract` om verder te gaan.")
            raise typer.Exit(2)


_VELDEN: dict[str, type] = {
    "bedrag": float, "maximum": float, "subsidieplafond": float, "startdatum": date, "deadline": date,
    "bedrag_type": str, "stapelen": str, "is_particulier": bool, "budget_op": bool, "doelgroep": list,
}
_KEUZES = {"bedrag_type": {"vast", "percentage", "per_m2", "lening", "onbekend"},
           "stapelen": {"ja", "nee", "onbekend"}}


def lees_correctie(tekst: str) -> tuple[str, Any]:
    """'maximum=1500' -> ('maximum', 1500.0); een lege waarde maakt het veld leeg."""
    veld, teken, waarde = tekst.partition("=")
    if not teken or veld not in _VELDEN:
        raise typer.BadParameter(f"Gebruik veld=waarde met een van: {', '.join(_VELDEN)}")
    soort = _VELDEN[veld]
    try:
        if soort is bool:
            return veld, {"ja": True, "true": True, "nee": False, "false": False}[waarde.lower()]
        if soort is list:
            return veld, [x.strip() for x in waarde.split(",") if x.strip()]
        if soort is str:
            if waarde not in _KEUZES[veld]:
                raise ValueError
            return veld, waarde
        if not waarde:
            return veld, None
        return veld, date.fromisoformat(waarde) if soort is date else float(waarde)
    except (ValueError, KeyError):
        raise typer.BadParameter(f"Ongeldige waarde voor {veld}: {waarde!r} (getal als 1500.50, datum als 2026-12-31)") from None


@app.command()
def review(
    id_: Annotated[Optional[int], typer.Option("--id", help="Toon of behandel één regeling")] = None,
    goedkeuren: Annotated[bool, typer.Option("--goedkeuren", help="De gegevens kloppen")] = False,
    afwijzen: Annotated[bool, typer.Option("--afwijzen", help="Geen regeling voor woningeigenaren")] = False,
    corrigeer: Annotated[Optional[list[str]], typer.Option(help="veld=waarde, herhaalbaar; keurt daarna goed")] = None,
) -> None:
    """Items bekijken, goedkeuren, afwijzen of corrigeren."""
    with _db() as (db, _):
        if id_ is None:
            if goedkeuren or afwijzen or corrigeer:
                raise typer.BadParameter("Geef ook --id op")
            _toon_review(db)
            return
        r = db.get(Regeling, id_)
        if r is None:
            raise typer.BadParameter(f"Regeling {id_} bestaat niet")
        if r.niveau == "landelijk" and corrigeer:
            raise typer.BadParameter("Pas landelijke bedragen aan in config/landelijk.json")
        if sum((goedkeuren, afwijzen, bool(corrigeer))) > 1:
            raise typer.BadParameter("Kies één van --goedkeuren, --afwijzen of --corrigeer")
        if not (goedkeuren or afwijzen or corrigeer):
            _toon_item(r, volledig=True)
            return
        nieuw = dict(lees_correctie(c) for c in corrigeer or [])
        if afwijzen:
            nieuw["is_particulier"] = False
        citaten = dict(r.citaten)
        for veld in set(nieuw) & set(citaten):
            citaten[veld] = "[handmatig gecorrigeerd]"
        pipeline.zet(db, r, **nieuw, citaten=citaten, needs_review=False)
        if r.niveau != "landelijk":
            pipeline.zet(db, r, status=pipeline.bepaal_status(r, vandaag()))
        db.commit()
        typer.echo(f"Regeling {id_} is bijgewerkt. Draai `export` om de pagina's te vernieuwen.")


def _toon_item(r: Regeling, volledig: bool = False) -> None:
    typer.echo(f"\n[{r.id}] {r.maatregel} | {r.niveau} | {r.titel[:110]}")
    typer.echo(f"     bron:  {r.bron_url}")
    typer.echo(f"     reden: {r.review_reden or '-'}")
    if r.onzeker_over:
        typer.echo(f"     onzeker over: {r.onzeker_over}")
    if volledig:
        for veld in (*_VELDEN, "status", "geldig_tot", "confidence"):
            waarde = getattr(r, veld)
            if veld in ("maximum", "subsidieplafond") and waarde is not None:
                waarde = euro(waarde)
            typer.echo(f"     {veld}: {waarde}")
        for v in r.voorwaarden:
            typer.echo(f"     voorwaarde: {v}")
        for veld, citaat in r.citaten.items():
            typer.echo(f"     citaat {veld}: \"{citaat}\"")


def _toon_review(db: Session) -> None:
    items = db.scalars(select(Regeling).where(Regeling.needs_review, Regeling.status != "verlopen")
                       .order_by(Regeling.niveau, Regeling.id)).all()
    for r in items:
        _toon_item(r)
    typer.echo(f"\n{len(items)} items voor review.")
    fouten = db.scalars(select(Brondocument).where(Brondocument.extractie_fout.is_not(None))).all()
    if fouten:
        typer.echo("\nDocumenten zonder bruikbare extractie (markeer met `negeer-document` als ze niet relevant zijn):")
        for d in fouten:
            typer.echo(f"  {d.extern_id}: {d.titel[:80]}\n     {d.bron_url}\n     {d.extractie_fout}")


@app.command("negeer-document")
def negeer_document(extern_id: Annotated[str, typer.Argument(help="Bijvoorbeeld CVDR123456")]) -> None:
    """Een document uit de controlelijst halen; het telt weer mee als de tekst verandert."""
    with _db() as (db, _):
        d = db.scalar(select(Brondocument).where(Brondocument.extern_id == extern_id))
        if d is None:
            raise typer.BadParameter(f"Onbekend document: {extern_id}")
        d.extractie_fout, d.geextraheerd_hash = None, d.brontekst_hash
        db.commit()
        typer.echo(f"{extern_id} wordt genegeerd.")


@app.command()
def export() -> None:
    """JSON per pagina, manifest, sitemap en redirects maken."""
    from subsidie_scraper.export.schrijven import exporteer
    with _db() as (db, s), _run(db, "export") as run:
        pipeline.sync_landelijk(db, None, s, run, vandaag())
        pipeline.werk_statussen_bij(db, run)
        db.commit()
        run.aantallen = run.aantallen | {"paginas": exporteer(db, s)}


@app.command()
def report() -> None:
    """Samenvatting van de laatste run."""
    with _db() as (db, _):
        run = db.scalar(select(Run).order_by(Run.id.desc()).limit(1))
        if run is None:
            typer.echo("Er is nog geen run geweest.")
            return
        _toon_rapport(db, run)


if __name__ == "__main__":
    app()
