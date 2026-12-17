#!/usr/bin/env python3
"""Export full-year structured Ordo JSON files for core Divinum Officium calendars.

Writes:
  OUT/base/<calendar>/<lang>/<year>.json
  OUT/manifest.json

Usage:
  python3 matins/ordo/build_ordo.py --years 2026,2027 --out /tmp/ordo
  python3 matins/ordo/build_ordo.py --years 2027 --calendars 1954,divino-afflatu-1962 --out /tmp/ordo
"""

import argparse
import concurrent.futures as cf
import datetime
import html
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MATINS = HERE.parent
REPO = MATINS.parent
CGI = REPO / "web" / "cgi-bin"
WWW = REPO / "web" / "www"
ORDO_DAY_PL = HERE / "ordo_day.pl"

sys.path.insert(0, str(MATINS / "daily"))
sys.path.insert(0, str(MATINS / "tools"))
import build_daily  # noqa: E402
import titles  # noqa: E402
from build_corpus import normalise_rank  # noqa: E402

CALENDARS = build_daily.CALENDARS
LANGUAGES = build_daily.LANGUAGES
DEFAULT_CALENDARS = [
    "1954",
    "divino-afflatu-1962",
    "1960",
    "monastic-1930",
    "monastic-1963",
    "dominican-1962",
]
HOURS = ["Matutinum", "Laudes", "Prima", "Vespera"]

COLOR_LATIN_TO_EN = {
    "albus": "white",
    "ruber": "red",
    "viridis": "green",
    "violaceus": "violet",
    "niger": "black",
    "rosaceus": "rose",
}

ORATION_LA = re.compile(r"^(Commemoratio|Pro |Ad |Contra |de S\. Maria|In Anniversario)")
ORATION_EN = re.compile(r"^(Commemoration|For |To |Against |Of |Of the |Collect|In |Prayer)")


# ------------------------------------------------------------------ HTML parsing

def clean_text(s):
    s = re.sub(r"(?i)<br\s*/?>", "\n", s or "")
    s = html.unescape(re.sub(r"(?s)<[^>]+>", "", s))
    return re.sub(r"[ \t]+", " ", s).strip()


def rows(page):
    """(latin_cell, local_cell) for each two-column row of a rendered DO page."""
    out = []
    for tr in re.findall(r"(?s)<TR>(.*?)</TR>", page or ""):
        tds = re.split(r"<TD VALIGN='TOP' WIDTH='50%'[^>]*>", tr)[1:]
        if tds:
            out.append((tds[0], tds[1] if len(tds) > 1 else ""))
    return out


def headline(page):
    m = re.search(r'(?s)<P ALIGN="?CENTER"?><FONT[^>]*>([^<]*~[^<]*)</FONT>(.*?)</P>', page or "")
    if not m:
        return "", ""
    return clean_text(m.group(1)), clean_text(m.group(2))


def red_heads(cell):
    return [
        clean_text(h)
        for h in re.findall(r'<FONT[^>]*COLOR="red"[^>]*>(?:<B>)?<I>(.*?)</I>', cell or "", re.S)
    ]


def comm_heads(cells, lang):
    word = "Commemoratio" if lang == "la" else "Commemoration"
    out = []
    for c in cells:
        for h in red_heads(c):
            if h.startswith(word):
                name = re.sub(rf"^{word}(\s+of)?[:\s]*", "", h).strip()
                if name and name not in out:
                    out.append(name)
    return out


def marker(page, name):
    if re.search(rf">\s*{name}(?:</[A-Za-z]+>|\s|<FONT[^>]*>)*\{{omittitur\}}", page or "", re.I):
        return False
    m = re.search(rf"<B><I>{name}</I></B></FONT>\s*<FONT[^>]*>\{{([^}}]*)\}}", page or "", re.I)
    if m:
        return "omittitur" not in m.group(1).lower()
    return None


def parse_hour(page):
    r = rows(page)
    la, loc = [a for a, _ in r], [b for _, b in r]
    h1, h2 = headline(page)
    return {
        "headline": h1,
        "subline": h2,
        "comm_la": comm_heads(la, "la"),
        "comm_local": comm_heads(loc, "en"),
        "preces": marker(page, "Preces Feriales"),
        "preces_dom": marker(page, "Preces Dominicales et Feriales"),
        "suffragium": marker(page, "Suffragium"),
    }


def parse_matins(page):
    lessons = [int(n) for n in re.findall(r">Lectio (\d+)<", page or "")] or [
        int(n) for n in re.findall(r"Lectio (\d+)", page or "")
    ]
    return {"lessons": max(lessons) if lessons else 0, "te_deum": "e Deum laudámus" in (page or "")}


def parse_mass(page):
    r = rows(page)
    out = {
        "headline": headline(page)[0],
        "gloria": None,
        "credo": None,
        "orations_la": [],
        "orations_local": [],
        "preface": "",
        "last_gospel": "",
        "super_populum": False,
    }
    for la, loc in r:
        hs = red_heads(la)
        if not hs:
            continue
        first = hs[0].strip()
        body = clean_text(la)
        if first == "Gloria":
            out["gloria"] = "omit." not in body[:40]
        elif first == "Credo":
            out["credo"] = "omit." not in body[:40]
        elif first == "Oratio":
            out["orations_la"] = [h.strip() for h in hs[1:] if ORATION_LA.match(h.strip())]
            out["orations_local"] = [h.strip() for h in red_heads(loc)[1:] if ORATION_EN.match(h.strip())]
        elif first == "Postcommunio":
            out["super_populum"] = "Oratio super populum" in hs
        elif first in ("Præfatio", "Prefatio"):
            m = re.search(r'Dignum et justum est\.(.*?)<FONT[^>]*COLOR="red"[^>]*><I>(.*?)</I>', la, re.S)
            out["preface"] = clean_text(m.group(2)) if m else ""
    blessing = next((i for i, (la, _) in enumerate(r) if "enedícat vos omnípotens Deus" in la), None)
    if blessing is not None:
        for la, _ in r[blessing + 1 : blessing + 3]:
            if "Evangélii" in la:
                hs = [h for h in red_heads(la) if h.strip()]
                ref = next((h for h in hs if re.match(r"^(Joann|Matt|Marc|Luc|Joh)", h)), "")
                comm = next((re.sub(r"^Commemoratio\s*", "", h) for h in hs if h.startswith("Commemoratio")), "")
                if "Inítium" in la or "Initium" in la or ref.startswith("Joann. 1"):
                    out["last_gospel"] = ""
                else:
                    out["last_gospel"] = (comm + " " if comm else "") + ref
                break
    return out


# ------------------------------------------------------------------ titles, ranks, colour

def officium_title(path, lang_dir, www_root=WWW):
    """Read [Officium] from a DO file, following @-references."""
    if not path:
        return ""
    for _ in range(4):
        p = www_root / "horas" / lang_dir / path
        if not p.suffix:
            p = p.with_suffix(".txt")
        if not p.exists():
            return ""
        s = p.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"\[Officium\]\n(.*?)\n", s)
        if m and not m.group(1).startswith("@"):
            return m.group(1).strip()
        ref = m.group(1) if m else (s.splitlines()[0] if s.startswith("@") else "")
        if not ref.startswith("@"):
            return ""
        path = ref[1:].split(":")[0] + ".txt"
    return ""


def liturgical_color(name, weekday=None):
    """Ported from breviarium/pipeline/ordo_extract.py (DO's liturgical_color + 1911 exceptions).

    Returns English colour name: white, red, green, violet, black, rose.
    """
    n = name or ""
    if re.search(r"(?:Beat|Sanct)(?:ae|æ) Mari", n) and "Vigil" not in n:
        c = "albus"
    elif re.search(r"Vigilia Pentecostes|Quattuor Temporum Pentecostes|Decollatione|Martyr|Reliquia", n, re.I):
        c = "ruber"
    elif re.search(r"Defunctorum|Parasceve|Morte", n, re.I):
        c = "niger"
    elif re.search(r"^In Vigilia Ascensionis|^In Vigilia Epiphaniæ", n):
        c = "albus"
    elif re.search(r"^Dominica III Adventus|^Dominica IV in Quadragesima", n):
        c = "rosaceus"
    elif re.search(
        r"Vigilia|Quattuor|Rogatio|Passion|Palmis|gesim|(?:Majoris )?Hebdomadæ(?: Sanctæ)?|Sabbato Sancto|"
        r"Dolorum|Ciner|Adventus",
        n,
        re.I,
    ) and not re.search(r"commemoratione|votivum", n, re.I):
        c = "violaceus"
    elif re.search(r"Conversione|Dedicatione|Cathedra|oann|Pasch|Confessor|Ascensio|Cena", n, re.I):
        c = "albus"
    elif re.search(r"Pentecosten(?!.*infra octavam)|Epiphaniam|post octavam", n, re.I):
        c = "viridis"
    elif re.search(r"Pentecostes|Evangel|Innocentium|Sanguinis|Cruc|Apostol", n, re.I):
        c = "ruber"
    else:
        c = "albus"

    if re.search(r"ante Portam Latinam", n):
        c = "ruber"
    if re.search(r"^Ss\. Innocentium|^SS\. Innocentium", n):
        c = "ruber" if weekday == 6 else "violaceus"
    if re.search(r"Vigilia Ascensionis", n):
        c = "albus"
    if re.search(r"Septem Dolorum", n):
        c = "albus"
    if re.search(r"Coena Domini|Cœna Domini", n):
        c = "albus"
    return COLOR_LATIN_TO_EN[c]


def short_rank(rank):
    """Compact rank label for calendar summaries and .ics titles."""
    r = (rank or "").strip()
    low = r.lower()
    if not r:
        return ""
    if re.search(r"\biv\.?\s*class(?:is)?\b|\b4th\s*class\b|\bfourth\s*class\b", low):
        return "IV cl."
    if re.search(r"\biii\.?\s*class(?:is)?\b|\b3rd\s*class\b|\bthird\s*class\b", low):
        return "III cl."
    if re.search(r"\bii\.?\s*class(?:is)?\b|\b2nd\s*class\b|\bsecond\s*class\b", low):
        return "II cl."
    if re.search(r"\bi\.?\s*class(?:is)?\b|\b1st\s*class\b|\bfirst\s*class\b", low):
        return "I cl."
    if "greater double" in low or "duplex majus" in low:
        return "Gr. dup."
    if "semidouble" in low or "semiduplex" in low:
        return "Semidup."
    if "double" in low or "duplex" in low:
        return "Dup."
    if "simple" in low or "simplex" in low:
        return "Simp."
    if "commemoration" in low or "commemoratio" in low:
        return "Comm."
    if "sunday" in low or "dominica" in low:
        return "Sun."
    if "feria" in low:
        return "Feria"
    return r


def format_rank(eng, raw_rank):
    fields = [f.strip() for f in (eng.get("rank_field") or "").split("\n")[0].split(";;")]
    if len(fields) > 1:
        norm = normalise_rank(fields[1], fields[2] if len(fields) > 2 else "")
        if norm:
            return norm
    return (raw_rank or "").strip()


def english_vespers(vespera_line, vespera_office_en):
    """Human-readable English summary of DO's concurrence line."""
    line = (vespera_line or "").strip()
    if not line:
        return ""
    if vespera_office_en and re.search(r"Vespera de sequenti", line, re.I):
        if re.search(r"com\.?\s*pr[aæ]ced", line, re.I):
            return f"First Vespers of {vespera_office_en}, with commemoration of the preceding"
        return f"First Vespers of {vespera_office_en}"
    if vespera_office_en and re.search(r"a capitulo de sequenti", line, re.I):
        return f"Vespers from the Chapter of {vespera_office_en}, with commemoration of the preceding"
    if re.search(r"Vespera de pr[aæ]cedenti", line, re.I):
        if vespera_office_en and re.search(r"com\.?\s*sequent", line, re.I):
            return f"Second Vespers of the day, with commemoration of {vespera_office_en}"
        return "Second Vespers of the day"
    return line


def build_day_record(iso_date, weekday, eng, pages, lang_code, lang_dir, www_root=WWW):
    """Assemble one canonical OrdoDay dict from DO engine JSON + rendered hour/Mass HTML."""
    lau = parse_hour(pages.get("Laudes", ""))
    ves = parse_hour(pages.get("Vespera", ""))
    pri = parse_hour(pages.get("Prima", ""))
    mat = parse_matins(pages.get("Matutinum", ""))
    mis = parse_mass(pages.get("Missa", ""))
    pri["quicumque"] = "Symbolum Athanasium" in pages.get("Prima", "")

    name_la, _, raw_rank = lau["headline"].partition("~")
    name_la = name_la.strip() or (eng.get("headline") or "").partition("~")[0].strip()
    rank = format_rank(eng, raw_rank)

    local_raw = officium_title(eng.get("winner"), lang_dir, www_root) or name_la
    if lang_code == "en":
        local_name = titles.english_title(name_la, local_raw)
        if local_name == name_la:
            local_name = titles.english_tempora(name_la)
    else:
        local_name = local_raw

    mname = mis["headline"].partition("~")[0].strip() or name_la
    color = liturgical_color(mname, weekday)

    comm_la = lau["comm_la"]
    comm_local = lau["comm_local"]
    commemorations = []
    for i in range(max(len(comm_la), len(comm_local))):
        la_item = comm_la[i] if i < len(comm_la) else comm_local[i]
        loc_item = comm_local[i] if i < len(comm_local) else la_item
        commemorations.append({"latin": la_item, "local": loc_item})

    ves_office_raw = officium_title(eng.get("vespera_winner"), lang_dir, www_root)
    ves_office_local = titles.english_title(ves_office_raw, ves_office_raw) if (lang_code == "en" and ves_office_raw) else ves_office_raw
    ves_line_la = (eng.get("vespera_line") or "").strip()
    ves_line_local = english_vespers(ves_line_la, ves_office_local) if lang_code == "en" else ves_line_la

    ves_comms = []
    for i in range(max(len(ves["comm_la"]), len(ves["comm_local"]))):
        la_item = ves["comm_la"][i] if i < len(ves["comm_la"]) else ves["comm_local"][i]
        loc_item = ves["comm_local"][i] if i < len(ves["comm_local"]) else la_item
        ves_comms.append({"latin": la_item, "local": loc_item})

    return {
        "date": iso_date,
        "weekday": weekday,
        "office": {
            "latin": name_la,
            "local": local_name,
            "file": eng.get("winner") or "",
        },
        "rank": rank,
        "rank_short": short_rank(rank),
        "color": color,
        "commemorations": commemorations,
        "matins": mat,
        "lauds": {
            "preces": bool(lau["preces"] or lau["preces_dom"]),
            "suffragium": bool(lau["suffragium"]),
        },
        "prime": {
            "quicumque": bool(pri["quicumque"]),
        },
        "vespers": {
            "latin": ves_line_la,
            "local": ves_line_local,
            "commemorations": ves_comms,
        },
        "mass": {
            "gloria": mis["gloria"],
            "credo": mis["credo"],
            "orations_la": mis["orations_la"],
            "orations_local": mis["orations_local"],
            "preface": mis["preface"],
            "last_gospel": mis["last_gospel"],
            "super_populum": mis["super_populum"],
        },
    }


# ------------------------------------------------------------------ harvesting

def year_dates(year):
    d = datetime.date(year, 1, 1)
    end = datetime.date(year, 12, 31)
    while d <= end:
        yield d
        d += datetime.timedelta(days=1)


def run_cmd(cmd, cwd):
    r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"command failed ({r.returncode}): {' '.join(cmd)}\n{r.stderr[:400]}")
    return r.stdout


def harvest_ordo_day_batch(version, dates):
    """Run ordo_day.pl once per batch of dates."""
    ds = [f"{d.month:02d}-{d.day:02d}-{d.year}" for d in dates]
    out = run_cmd(["perl", str(ORDO_DAY_PL), str(CGI / "horas"), version, *ds], REPO)
    records = {}
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        records[obj["date"]] = obj
    return records


def harvest_day_pages(version, lang_dir, d):
    ds = f"{d.month:02d}-{d.day:02d}-{d.year}"
    pages = {}
    for h in HOURS:
        pages[h] = run_cmd(
            ["perl", "officium.pl", f"version={version}", f"date={ds}", f"command=pray{h}", "lang1=Latin", f"lang2={lang_dir}"],
            CGI / "horas",
        )
    pages["Missa"] = run_cmd(
        ["perl", "missa.pl", f"version={version}", f"date={ds}", "command=praySanctaMissa", "lang1=Latin", f"lang2={lang_dir}"],
        CGI / "missa",
    )
    return d, pages


def git_rules_version():
    try:
        return subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "--short=12", "HEAD"], text=True).strip()
    except Exception:
        return "dev"


def build_year(calendar_slug, lang_code, year, workers, rules_version):
    version, cal_name = CALENDARS[calendar_slug]
    lang_dir, _ = LANGUAGES[lang_code]
    all_dates = list(year_dates(year))
    eng_by_mdy = harvest_ordo_day_batch(version, all_dates)

    days_out = {}
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(harvest_day_pages, version, lang_dir, d) for d in all_dates]
        for fut in cf.as_completed(futs):
            d, pages = fut.result()
            mdy = f"{d.month:02d}-{d.day:02d}-{d.year}"
            iso = d.isoformat()
            days_out[iso] = build_day_record(iso, d.weekday(), eng_by_mdy[mdy], pages, lang_code, lang_dir)

    ordered_days = {k: days_out[k] for k in sorted(days_out)}
    return {
        "schema": 1,
        "year": year,
        "calendar": calendar_slug,
        "calendar_name": cal_name,
        "lang": lang_code,
        "rules_version": rules_version,
        "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "days": ordered_days,
    }


def merge_manifest(existing, built_entries, rules_version):
    """Merge newly built (calendar, lang, year) entries into an Ordo manifest."""
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {
        "generated": now,
        "rules_version": rules_version,
        "calendars": dict((existing or {}).get("calendars") or {}),
        "languages": {k: v[1] for k, v in LANGUAGES.items()},
    }
    for cal_slug, lang_code, year in built_entries:
        cal_name = CALENDARS[cal_slug][1]
        cal_entry = dict(out["calendars"].get(cal_slug) or {"name": cal_name, "languages": {}})
        cal_entry["name"] = cal_name
        langs = dict(cal_entry.get("languages") or {})
        years = set(langs.get(lang_code) or [])
        years.add(int(year))
        langs[lang_code] = sorted(years)
        cal_entry["languages"] = langs
        out["calendars"][cal_slug] = cal_entry
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build core yearly Ordo JSON files.")
    ap.add_argument("--years", required=True, help="Comma-separated years, e.g. 2026,2027")
    ap.add_argument("--calendars", default=",".join(DEFAULT_CALENDARS), help="Comma-separated calendar slugs (or 'all')")
    ap.add_argument("--langs", default="en", help="Comma-separated language codes")
    ap.add_argument("--out", required=True, help="Output directory")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 4)
    args = ap.parse_args(argv)

    years = [int(y.strip()) for y in args.years.split(",") if y.strip()]
    if args.calendars.strip().lower() == "all":
        calendars = list(CALENDARS.keys())
    else:
        calendars = [c.strip() for c in args.calendars.split(",") if c.strip()]
    langs = [l.strip() for l in args.langs.split(",") if l.strip()]

    for c in calendars:
        if c not in CALENDARS:
            ap.error(f"unknown calendar: {c}")
    for l in langs:
        if l not in LANGUAGES:
            ap.error(f"unknown language: {l}")

    out_dir = Path(args.out)
    rules_version = git_rules_version()
    built = []

    for cal in calendars:
        for lang in langs:
            for year in years:
                print(f"Building ordo {cal}/{lang}/{year}...", flush=True)
                doc = build_year(cal, lang, year, args.workers, rules_version)
                target = out_dir / "base" / cal / lang / f"{year}.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                built.append((cal, lang, year))

    manifest_path = out_dir / "manifest.json"
    existing = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else None
    manifest = merge_manifest(existing, built, rules_version)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(built)} ordo files + manifest to {out_dir}")


if __name__ == "__main__":
    main()
