"""Instellingen. Alles is te overschrijven via omgevingsvariabelen of .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent

MAATREGELEN: dict[str, dict[str, str]] = {
    "isolatie": {"naam": "Isolatie", "meta": "Isolatiesubsidie"},
    "zonnepanelen": {"naam": "Zonnepanelen", "meta": "Zonnepanelensubsidie"},
    "kozijnen-glas": {"naam": "Kozijnen en glas", "meta": "Kozijnen- en glassubsidie"},
    "thuisbatterij": {"naam": "Thuisbatterij", "meta": "Thuisbatterijsubsidie"},
    "warmtepomp": {"naam": "Warmtepomp", "meta": "Warmtepompsubsidie"},
    "monument": {"naam": "Monument", "meta": "Monumentensubsidie"},
}

# Zoektermen voor CVDR/Gemeenteblad, altijd gecombineerd met "subsidie".
ZOEKTERMEN = [
    "isolatie", "zonnepanelen", "warmtepomp", "kozijnen", "glas", "thuisbatterij",
    "verduurzaming", "duurzaamheidsmaatregelen", "energiebesparing", "monument",
    "Lokale Aanpak Isolatie",
]

# Regelingen met deze woorden in de titel bevatten nooit zelf een subsidierecht.
TITEL_UITSLUITEN = [
    "mandaat", "bouwverordening", "omgevingsplan", "omgevingsverordening", "begroting",
    "legesverordening", "tarieventabel", "archief", "welstand", "bestemmingsplan",
    "algemene plaatselijke verordening", "omgevingsvisie", "structuurvisie",
    "inkoopvoorwaarden", "organisatiebesluit", "organisatieregeling", "delegatie",
]

# Regelingen over deze onderwerpen zijn niet voor woningeigenaren. Ze vallen af als de titel
# niet ook over wonen of verduurzamen gaat (zie cvdr.reden_overslaan).
TITEL_ANDER_ONDERWERP = [
    "sport", "evenement", "cultuur", "kunst", "onderwijs", "school", "jeugd", "zorg", "welzijn",
    "agrarisch", "landbouw", "natuur", "landschap", "platteland", "leader", "glb", "pop3",
    "mkb", "ondernem", "bedrijv", "econom", "toeris", "recreatie", "mobiliteit", "verkeer",
    "maatschappelijk vastgoed", "maatschappelijke organisatie", "peuter", "kinderopvang",
    "bibliothe", "museum", "musea", "speeltuin", "innovatie", "arbeidsmarkt", "grondbeleid",
    "handhaving", "wervengebied",
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", env_ignore_empty=True)

    contact_email: str = ""
    database_url: str = "sqlite:///data/subsidies.db"
    base_url: str = "https://woningsubsidiewijzer.nl"

    data_dir: Path = ROOT / "data"
    export_dir: Path = ROOT / "export"
    landelijk_pad: Path = ROOT / "config" / "landelijk.json"
    overrides_pad: Path = ROOT / "config" / "gemeente_overrides.json"

    # Scrapen
    min_interval: float = 1.0
    max_pogingen: int = 5
    sru_cache_uren: float = 20
    sru_api_toestaan: bool = True
    bekendmakingen_dagen: int = 400
    hervat_dagen: int = 7

    # Extractie: "claude-code" gebruikt je Claude-inlog, "api" vraagt een API-key
    llm_backend: Literal["claude-code", "api"] = "claude-code"
    claude_code_pad: str = "claude"
    claude_code_model: str = "sonnet"
    claude_code_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    anthropic_model: str = "claude-opus-5-5"
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    llm_max_tokens: int = 16000
    llm_max_tekens: int = 1_500_000  # langer past mogelijk niet in het contextvenster
    min_confidence: float = 0.7
    # Alleen voor `extract --schatting`; tarief van claude-opus-5-5 per miljoen tokens.
    prijs_input: float = 4.0
    prijs_output: float = 20.0

    # Export
    landelijk_max_dagen: int = 90
    index_lokaal: bool = True
    index_regionaal: bool = True
    index_alleen_landelijk: bool = False
    index_hubs: bool = True

    @property
    def db_url(self) -> str:
        """Relatieve sqlite-paden gelden ten opzichte van de projectmap."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            pad = self.database_url[len(prefix):]
            if pad and pad != ":memory:" and not Path(pad).is_absolute():
                return prefix + (ROOT / pad).as_posix()
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
