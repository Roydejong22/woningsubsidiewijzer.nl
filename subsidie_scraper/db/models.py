"""Databasemodel. Alleen generieke SQL-types, zodat Postgres ook werkt."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def nu() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Provincie(Base):
    __tablename__ = "provincies"
    id: Mapped[int] = mapped_column(primary_key=True)
    naam: Mapped[str] = mapped_column(String(100), unique=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    laatst_gescraped: Mapped[datetime | None] = mapped_column(DateTime)
    gemeenten: Mapped[list[Gemeente]] = relationship(back_populates="provincie")


class Gemeente(Base):
    __tablename__ = "gemeenten"
    id: Mapped[int] = mapped_column(primary_key=True)
    naam: Mapped[str] = mapped_column(String(100))            # weergavenaam
    officiele_naam: Mapped[str] = mapped_column(String(100))  # zoals bij CBS
    slug: Mapped[str] = mapped_column(String(100), index=True)
    cbs_code: Mapped[str] = mapped_column(String(10), unique=True)
    provincie_id: Mapped[int] = mapped_column(ForeignKey("provincies.id"))
    # [{naam, slug, reden, gesplitst}]
    aliassen: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # [{cbs_code, soort: grens|nabij, afstand_km}]
    buurgemeenten: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    x: Mapped[float] = mapped_column(Float)  # middelpunt in RD-meters
    y: Mapped[float] = mapped_column(Float)
    actief: Mapped[bool] = mapped_column(Boolean, default=True)  # False na een herindeling
    laatst_gescraped: Mapped[datetime | None] = mapped_column(DateTime)
    provincie: Mapped[Provincie] = relationship(back_populates="gemeenten")


class Brondocument(Base):
    """Opgehaalde brontekst. Scheidt het scrapen van de AI-extractie."""
    __tablename__ = "brondocumenten"
    id: Mapped[int] = mapped_column(primary_key=True)
    soort: Mapped[str] = mapped_column(String(20))  # cvdr | bekendmaking
    extern_id: Mapped[str] = mapped_column(String(60), unique=True)  # CVDR123 of gmb-2026-1
    versie: Mapped[int | None] = mapped_column(Integer)
    niveau: Mapped[str] = mapped_column(String(20))
    gemeente_id: Mapped[int | None] = mapped_column(ForeignKey("gemeenten.id"), index=True)
    provincie_id: Mapped[int | None] = mapped_column(ForeignKey("provincies.id"), index=True)
    titel: Mapped[str] = mapped_column(Text)
    bron_url: Mapped[str] = mapped_column(Text)
    geldig_vanaf: Mapped[date | None] = mapped_column(Date)
    geldig_tot: Mapped[date | None] = mapped_column(Date)  # laatste dag van geldigheid
    brontekst: Mapped[str] = mapped_column(Text)
    brontekst_hash: Mapped[str] = mapped_column(String(64))
    geextraheerd_hash: Mapped[str | None] = mapped_column(String(64))
    extractie: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    extractie_fout: Mapped[str | None] = mapped_column(Text)
    overgeslagen: Mapped[str | None] = mapped_column(Text)  # reden uit het voorfilter
    laatst_gecontroleerd: Mapped[datetime] = mapped_column(DateTime, default=nu)


class Regeling(Base):
    """Eén rij per regeling per maatregel."""
    __tablename__ = "regelingen"
    id: Mapped[int] = mapped_column(primary_key=True)
    sleutel: Mapped[str] = mapped_column(String(120), unique=True)  # CVDR123:isolatie
    brondocument_id: Mapped[int | None] = mapped_column(ForeignKey("brondocumenten.id"), index=True)
    niveau: Mapped[str] = mapped_column(String(20), index=True)  # gemeente | provincie | landelijk
    gemeente_id: Mapped[int | None] = mapped_column(ForeignKey("gemeenten.id"), index=True)
    provincie_id: Mapped[int | None] = mapped_column(ForeignKey("provincies.id"), index=True)
    cvdr_id: Mapped[str | None] = mapped_column(String(60))
    titel: Mapped[str] = mapped_column(Text)
    maatregel: Mapped[str] = mapped_column(String(40), index=True)
    doelgroep: Mapped[list[str]] = mapped_column(JSON, default=list)
    is_particulier: Mapped[bool] = mapped_column(Boolean, default=False)
    bedrag_type: Mapped[str] = mapped_column(String(20), default="onbekend")
    bedrag: Mapped[float | None] = mapped_column(Float)
    maximum: Mapped[float | None] = mapped_column(Float)
    voorwaarden: Mapped[list[str]] = mapped_column(JSON, default=list)
    startdatum: Mapped[date | None] = mapped_column(Date)
    deadline: Mapped[date | None] = mapped_column(Date)
    subsidieplafond: Mapped[float | None] = mapped_column(Float)
    stapelen: Mapped[str] = mapped_column(String(10), default="onbekend")  # ja | nee | onbekend
    budget_op: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="onbekend", index=True)
    bron_url: Mapped[str] = mapped_column(Text)
    geldig_vanaf: Mapped[date | None] = mapped_column(Date)
    geldig_tot: Mapped[date | None] = mapped_column(Date)
    brontekst_hash: Mapped[str | None] = mapped_column(String(64))
    citaten: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    confidence: Mapped[float | None] = mapped_column(Float)
    onzeker_over: Mapped[str | None] = mapped_column(Text)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    review_reden: Mapped[str | None] = mapped_column(Text)
    laatst_gecontroleerd: Mapped[datetime] = mapped_column(DateTime, default=nu)
    aangemaakt: Mapped[datetime] = mapped_column(DateTime, default=nu)
    gewijzigd: Mapped[datetime] = mapped_column(DateTime, default=nu)


class Wijziging(Base):
    __tablename__ = "wijzigingslog"
    id: Mapped[int] = mapped_column(primary_key=True)
    regeling_id: Mapped[int] = mapped_column(ForeignKey("regelingen.id"), index=True)
    veld: Mapped[str] = mapped_column(String(50))
    oud: Mapped[str | None] = mapped_column(Text)
    nieuw: Mapped[str | None] = mapped_column(Text)
    datum: Mapped[datetime] = mapped_column(DateTime, default=nu)


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    commando: Mapped[str] = mapped_column(String(100))
    start: Mapped[datetime] = mapped_column(DateTime, default=nu)
    einde: Mapped[datetime | None] = mapped_column(DateTime)
    aantallen: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    fouten: Mapped[list[str]] = mapped_column(JSON, default=list)
    checkpoint: Mapped[list[str]] = mapped_column(JSON, default=list)  # klaar: GM0344, PV:utrecht
