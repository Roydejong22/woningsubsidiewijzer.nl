"""HTTP-client: 1 verzoek per seconde per domein, robots.txt, retries en schijfcache."""
from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from protego import Protego

from config.settings import Settings
from subsidie_scraper.tekst import sha256

log = logging.getLogger(__name__)

# Door KOOP gedocumenteerde hergebruik-API's (Handleiding SRU 2.0, data.overheid.nl).
# Hun robots.txt blokkeert alles; de handleiding nodigt ontwikkelaars juist uit deze
# paden geautomatiseerd te gebruiken. Alleen exact deze paden zijn uitgezonderd.
SRU_PADEN = {
    ("zoekservice.overheid.nl", "/sru/Search"),
    ("repository.overheid.nl", "/sru"),
}
HERHAALBAAR = {408, 425, 429, 500, 502, 503, 504}


class RobotsVerbod(RuntimeError):
    pass


class HttpClient:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None,
                 slaap: Callable[[float], None] = time.sleep):
        if "@" not in settings.contact_email:
            raise SystemExit("Zet CONTACT_EMAIL in .env; dat adres komt in de User-Agent.")
        self.s = settings
        self.user_agent = f"SubsidieScraper/0.1 (+mailto:{settings.contact_email})"
        self._client = httpx.Client(timeout=60, transport=transport,
                                    headers={"User-Agent": self.user_agent})
        self._slaap = slaap
        self._volgende: dict[str, float] = {}
        self._robots: dict[str, Protego] = {}
        self.cache_dir = settings.data_dir / "cache"

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # -- beleefdheid ------------------------------------------------------
    def _wacht(self, host: str, interval: float) -> None:
        nu = time.monotonic()
        moment = max(nu, self._volgende.get(host, 0.0))
        if moment > nu:
            self._slaap(moment - nu)
        self._volgende[host] = max(moment, time.monotonic()) + interval

    def _robots_voor(self, schema: str, host: str) -> Protego:
        if host not in self._robots:
            r = self._ruw(f"{schema}://{host}/robots.txt", host, self.s.min_interval, follow=True)
            if r.status_code == 200 and "<html" not in r.text[:500].lower():
                regels = r.text
            elif 400 <= r.status_code < 500 or r.status_code == 200:
                regels = ""  # geen robots.txt: alles toegestaan (RFC 9309)
            else:
                raise RobotsVerbod(f"robots.txt van {host} niet leesbaar ({r.status_code})")
            self._robots[host] = Protego.parse(regels)
        return self._robots[host]

    def _controleer(self, url: str) -> float:
        """Geeft het interval voor dit domein, of gooit RobotsVerbod."""
        deel = urlsplit(url)
        host = deel.hostname or ""
        if (host, deel.path) in SRU_PADEN:
            if not self.s.sru_api_toestaan:
                raise RobotsVerbod(f"{host}: SRU_API_TOESTAAN staat uit en robots.txt verbiedt dit")
            return self.s.min_interval
        robots = self._robots_voor(deel.scheme, host)
        if not robots.can_fetch(url, self.user_agent):
            raise RobotsVerbod(f"robots.txt verbiedt {url}")
        return max(self.s.min_interval, float(robots.crawl_delay(self.user_agent) or 0))

    # -- ophalen ----------------------------------------------------------
    def _ruw(self, url: str, host: str, interval: float, follow: bool = False) -> httpx.Response:
        fout: Exception | None = None
        for poging in range(self.s.max_pogingen):
            self._wacht(host, interval)
            wacht = min(60.0, 2.0 ** poging) + random.uniform(0, 1)
            try:
                r = self._client.get(url, follow_redirects=follow)
            except httpx.TransportError as e:
                fout = e
            else:
                if r.status_code not in HERHAALBAAR:
                    return r
                fout = httpx.HTTPStatusError(f"{r.status_code} voor {url}", request=r.request, response=r)
                na = r.headers.get("retry-after", "")
                if na.isdigit():
                    wacht = max(wacht, min(300.0, float(na)))
            if poging + 1 < self.s.max_pogingen:
                log.warning("Poging %d mislukt (%s); opnieuw over %.0fs", poging + 1, fout, wacht)
                self._slaap(wacht)
        assert fout is not None
        raise fout

    def _cachepad(self, url: str) -> Path:
        sleutel = sha256(url)
        return self.cache_dir / (urlsplit(url).hostname or "x") / sleutel[:2] / sleutel

    def get_text(self, url: str, params: dict[str, str] | None = None, *,
                 max_uren: float | None = 20, schoon: Callable[[str], str] | None = None) -> str:
        """Haal tekst op. max_uren=None: cache verloopt nooit.

        `schoon` draait vóór het opslaan, zodat er geen persoonsgegevens in de cache komen.
        """
        if params:
            url = str(httpx.URL(url, params=params))
        pad = self._cachepad(url)
        if pad.exists() and (max_uren is None or time.time() - pad.stat().st_mtime < max_uren * 3600):
            return pad.read_text(encoding="utf-8")

        doel = url
        for _ in range(5):  # redirects zelf volgen: elk doel krijgt een eigen robots-check
            interval = self._controleer(doel)
            r = self._ruw(doel, urlsplit(doel).hostname or "", interval)
            if r.is_redirect and r.next_request:
                doel = str(r.next_request.url)
                continue
            break
        else:
            raise RuntimeError(f"Te veel redirects voor {url}")
        r.raise_for_status()
        tekst = r.content.decode(r.encoding or "utf-8", errors="replace")
        if schoon:
            tekst = schoon(tekst)
        pad.parent.mkdir(parents=True, exist_ok=True)
        tijdelijk = pad.with_suffix(".tmp")
        tijdelijk.write_text(tekst, encoding="utf-8", newline="")
        tijdelijk.replace(pad)
        return tekst
