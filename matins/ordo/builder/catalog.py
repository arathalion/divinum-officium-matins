"""Curated catalogs for dioceses, orders, congregations, supplements, and titular saints."""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent
WWW = REPO / "web" / "www"
CATALOG_JSON = HERE / "catalog_data.json"


def infer_dignity(latin_name):
    n = latin_name or ""
    if re.search(
        r"Domini|Christi|Salvator|Crucis|Sanguinis|Cordis Jesu|Transfigurat|Circumcis|Epiphan|Nativitate Domini|Dedication",
        n,
        re.I,
    ):
        return "lord"
    if re.search(r"(?:Beat|Sanct)(?:ae|æ) Mari|Immaculat|Assumpt|Rosari|Guadalupe|Carmel|Lourd|Merced|Dolorum", n, re.I):
        return "bvm"
    if re.search(r"Michael|Gabriel|Raphael|Angel", n, re.I):
        return "angel"
    if re.search(r"Joannis Baptist", n, re.I):
        return "john_baptist"
    if re.search(r"Joseph", n, re.I):
        return "joseph"
    if re.search(r"Apostol|Evangelist", n, re.I):
        return "apostle"
    return "other"


def infer_common(rank_line):
    m = re.search(r";;(?:ex|vide)\s+(C\d+[a-z0-9-]*)", rank_line or "", re.I)
    return m.group(1) if m else "C5"


def _read_field(text, section):
    m = re.search(rf"\[{section}\]\n([^\n]+)", text)
    return m.group(1).strip() if m else ""


def build_titular_catalog(www_root=WWW):
    """Build searchable catalog of saints/mysteries from DO's Sancti/ files."""
    la_dir = Path(www_root) / "horas" / "Latin" / "Sancti"
    en_dir = Path(www_root) / "horas" / "English" / "Sancti"
    entries = {}

    if la_dir.is_dir():
        for p in sorted(la_dir.glob("*.txt")):
            stem = p.stem
            # Primary MM-DD files and well-known named variants (skip octave/vigil helpers)
            m = re.match(r"^(\d\d-\d\d)([a-z0-9_-]*)$", stem)
            if not m:
                continue
            mmdd, suffix = m.group(1), m.group(2)
            if suffix and suffix not in ("", "o", "da", "n", "cc"):
                continue
            la_text = p.read_text(encoding="utf-8", errors="replace")
            latin = _read_field(la_text, "Officium")
            rank_line = _read_field(la_text, "Rank")
            if not latin or latin.startswith("@") or re.search(r"Octav|Vigil", latin, re.I):
                continue
            en_path = en_dir / p.name
            local = _read_field(en_path.read_text(encoding="utf-8", errors="replace"), "Officium") if en_path.exists() else ""
            if not local or local.startswith("@"):
                local = latin
            cid = f"Sancti/{stem}"
            entries[cid] = {
                "id": cid,
                "date": mmdd,
                "latin": latin,
                "local": local,
                "dignity": infer_dignity(latin),
                "common": infer_common(rank_line),
                "inherit": cid,
            }

    # Ensure key special mysteries/commons are always available as Titulars
    specials = [
        {
            "id": "Special/sacred-heart",
            "date": "06-19",
            "latin": "Sacratissimi Cordis Domini Nostri Jesu Christi",
            "local": "Most Sacred Heart of Jesus",
            "dignity": "lord",
            "common": "C8",
            "inherit": "Tempora/Pent02-5",
        },
        {
            "id": "Special/holy-trinity",
            "date": "06-01",
            "latin": "In Festo Sanctissimae Trinitatis",
            "local": "The Most Holy Trinity",
            "dignity": "lord",
            "common": "C8",
            "inherit": "Tempora/Pent01-0",
        },
        {
            "id": "Special/corpus-christi",
            "date": "06-11",
            "latin": "In Festo Sanctissimi Corporis Christi",
            "local": "Corpus Christi",
            "dignity": "lord",
            "common": "C8",
            "inherit": "Tempora/Pent01-4",
        },
        {
            "id": "Special/guadalupe",
            "date": "12-12",
            "latin": "In Festo B. Mariae Virginis de Guadalupe",
            "local": "Our Lady of Guadalupe",
            "dignity": "bvm",
            "common": "C11",
            "inherit": "Sancti/12-12",
        },
    ]
    for s in specials:
        entries.setdefault(s["id"], s)

    return entries


def load_catalog(www_root=WWW):
    base = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
    base["titulars"] = build_titular_catalog(www_root)
    return base


def public_catalog_view(catalog):
    """Compact payload for /v1/catalog (UI pickers)."""
    return {
        "countries": {k: {"name": v["name"]} for k, v in catalog["countries"].items()},
        "dioceses": {
            k: {"name": v["name"], "country": v["country"]}
            for k, v in catalog["dioceses"].items()
        },
        "orders": {
            k: {
                "name": v["name"],
                "base_calendars": v["base_calendars"],
                "congregations": {ck: {"name": cv["name"]} for ck, cv in v["congregations"].items()},
            }
            for k, v in catalog["orders"].items()
        },
        "order_attachments": {
            k: {"name": v["name"], "order": v["order"]}
            for k, v in catalog["order_attachments"].items()
        },
        "titulars": sorted(
            [
                {"id": v["id"], "date": v["date"], "local": v["local"], "latin": v["latin"]}
                for v in catalog["titulars"].values()
            ],
            key=lambda x: (x["local"].lower(), x["date"]),
        ),
    }
