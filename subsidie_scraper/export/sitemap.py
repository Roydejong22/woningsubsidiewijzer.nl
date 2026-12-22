from __future__ import annotations

from typing import Any
from xml.etree import ElementTree as ET


def bouw_sitemap(manifest: list[dict[str, Any]], base_url: str) -> str:
    """Alleen pagina's met index: true."""
    ET.register_namespace("", "http://www.sitemaps.org/schemas/sitemap/0.9")
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    root = ET.Element(f"{ns}urlset")
    for p in manifest:
        if p["index"]:
            url = ET.SubElement(root, f"{ns}url")
            ET.SubElement(url, f"{ns}loc").text = base_url.rstrip("/") + p["url"]
            ET.SubElement(url, f"{ns}lastmod").text = p["laatst_gewijzigd"]
    if len(root) > 50_000:
        raise RuntimeError("Meer dan 50.000 URL's: splits de sitemap")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")
