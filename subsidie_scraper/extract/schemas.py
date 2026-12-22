"""Uitvoerschema's voor de LLM. Pydantic valideert elk antwoord."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

MaatregelSlug = Literal["isolatie", "zonnepanelen", "kozijnen-glas", "thuisbatterij",
                        "warmtepomp", "monument"]
Doelgroep = Literal["eigenaar-bewoner", "huurder", "VvE", "monumenteigenaar", "overig"]
BedragType = Literal["vast", "percentage", "per_m2", "lening", "onbekend"]


def _zonder_quotes(v: object) -> object:
    """Het model zet een datum soms tussen extra aanhalingstekens: '"2025-01-01"'."""
    if isinstance(v, str):
        v = v.strip().strip('"\'').strip()
        return v or None
    return v


class MaatregelBedrag(BaseModel):
    """Bedragen staan per maatregel: één regeling heeft vaak meerdere tarieven."""
    maatregel: MaatregelSlug
    bedrag_type: BedragType
    bedrag: float | None = Field(description="Bedrag in euro, of het percentage bij 'percentage'")
    bedrag_citaat: str | None = Field(description="Letterlijke brontekst met het bedrag")
    maximum: float | None = Field(description="Maximale subsidie of lening per woning in euro")
    maximum_citaat: str | None = Field(description="Letterlijke brontekst met het maximum")


class RegelingExtractie(BaseModel):
    is_particulier: bool = Field(description="True als particulieren voor hun eigen woning kunnen aanvragen")
    doelgroep: list[Doelgroep]
    maatregelen: list[MaatregelBedrag]
    voorwaarden: list[str] = Field(description="Maximaal 5 korte voorwaarden in gewone taal")
    startdatum: date | None = Field(description="Eerste dag waarop aanvragen kan")
    startdatum_citaat: str | None
    deadline: date | None = Field(description="Laatste dag waarop aanvragen kan")
    deadline_citaat: str | None
    subsidieplafond: float | None = Field(description="Totaal beschikbaar budget in euro")
    subsidieplafond_citaat: str | None
    stapelen: Literal["ja", "nee", "onbekend"] = Field(
        description="Mag dit gecombineerd worden met andere subsidies, zoals ISDE?")
    stapelen_citaat: str | None
    confidence: float = Field(description="0 tot 1")
    onzeker_over: str | None

    _datums = field_validator("startdatum", "deadline", mode="before")(_zonder_quotes)

    @field_validator("voorwaarden")
    @classmethod
    def _max5(cls, v: list[str]) -> list[str]:
        return [x.strip() for x in v if x.strip()][:5]

    @field_validator("confidence")
    @classmethod
    def _tussen(cls, v: float) -> float:
        if not 0 <= v <= 1:
            raise ValueError("confidence moet tussen 0 en 1 liggen")
        return v

    @field_validator("maatregelen")
    @classmethod
    def _uniek(cls, v: list[MaatregelBedrag]) -> list[MaatregelBedrag]:
        if len({m.maatregel for m in v}) != len(v):
            raise ValueError("elke maatregel mag maar één keer voorkomen")
        return v


class Aanvulling(BaseModel):
    """Wat een plafond- of openstellingsbesluit over één bestaande regeling zegt."""
    cvdr_id: str = Field(description="Id uit de kandidatenlijst")
    startdatum: date | None
    startdatum_citaat: str | None
    deadline: date | None
    deadline_citaat: str | None
    subsidieplafond: float | None
    subsidieplafond_citaat: str | None
    budget_op: bool = Field(description="True als er staat dat het budget op of het loket gesloten is")
    budget_op_citaat: str | None

    _datums = field_validator("startdatum", "deadline", mode="before")(_zonder_quotes)


class BekendmakingExtractie(BaseModel):
    aanvullingen: list[Aanvulling]
