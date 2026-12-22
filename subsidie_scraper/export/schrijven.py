"""Schrijft pagina's, manifest, sitemap en redirects naar de exportmap."""
from __future__ import annotations

import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from config.settings import Settings
from subsidie_scraper.export.pages import Pagina, Site
from subsidie_scraper.export.redirects import bouw_redirects
from subsidie_scraper.export.sitemap import bouw_sitemap
from subsidie_scraper.tekst import sha256, vandaag


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=lambda d: d.isoformat()) + "\n"


def _inhoud_hash(pagina: Pagina) -> str:
    """Hash zonder controledatums: alleen nakijken maakt een pagina niet 'gewijzigd'."""
    def kaal(x: Any) -> Any:
        if isinstance(x, dict):
            return {k: kaal(v) for k, v in x.items()
                    if not k.startswith("laatst_gecontroleerd") and k != "gecontroleerd_op"}
        return [kaal(v) for v in x] if isinstance(x, list) else x
    return sha256(_json(kaal(pagina)))


def _schrijf(pad: Path, tekst: str) -> None:
    pad.parent.mkdir(parents=True, exist_ok=True)
    tijdelijk = pad.with_name(pad.name + ".tmp")
    tijdelijk.write_text(tekst, encoding="utf-8", newline="\n")
    tijdelijk.replace(pad)


def exporteer(db: Session, s: Settings, dag: date | None = None) -> dict[str, int]:
    """Geeft het aantal pagina's per content_kwaliteit terug."""
    dag = dag or vandaag()
    site = Site(db, s, dag)
    if not site.gemeenten:
        raise SystemExit("Nog geen gemeenten in de database. Draai eerst: sync-gemeenten")
    map_ = s.export_dir
    manifest_pad = map_ / "pages_manifest.json"
    vorig = ({p["url"]: p for p in json.loads(manifest_pad.read_text(encoding="utf-8"))["paginas"]}
             if manifest_pad.exists() else {})

    manifest, aantallen = [], Counter()
    for bestand, pagina in site.alle_paginas():
        hash_ = _inhoud_hash(pagina)
        oud = vorig.get(pagina["url"])
        gewijzigd = oud["laatst_gewijzigd"] if oud and oud["hash"] == hash_ else dag.isoformat()
        _schrijf(map_ / bestand, _json(pagina | {"laatst_gewijzigd": gewijzigd}))
        manifest.append({"url": pagina["url"], "bestand": bestand, "paginatype": pagina["paginatype"],
                         "content_kwaliteit": pagina["content_kwaliteit"], "index": pagina["index"],
                         "laatst_gewijzigd": gewijzigd, "hash": hash_})
        aantallen[pagina["content_kwaliteit"]] += 1

    # Ruim alleen bestanden op die een vorige export zelf heeft gemaakt.
    for bestand in {p["bestand"] for p in vorig.values()} - {p["bestand"] for p in manifest}:
        pad = (map_ / bestand).resolve()
        if pad.is_relative_to(map_.resolve()):
            pad.unlink(missing_ok=True)

    _schrijf(map_ / "sitemap.xml", bouw_sitemap(manifest, s.base_url))
    _schrijf(map_ / "redirects.json", _json(bouw_redirects(site.gemeenten)))
    _schrijf(manifest_pad, _json({"gemaakt_op": dag, "aantal": len(manifest), "paginas": manifest}))
    return dict(aantallen)
