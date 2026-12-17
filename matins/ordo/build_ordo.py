#!/usr/bin/env python3
"""Export full-year structured Ordo JSON files for core Divinum Officium calendars,
matching the Pre-55 Project breviarium Ordo conventions (traditional Latin abbreviations
and paired English entries, kalendar *L1*/*I* marks, Cum sanctissima ad lib. notes).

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
CUM_SANCTISSIMA_PATH = HERE / "cum-sanctissima.json"

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(MATINS / "daily"))
sys.path.insert(0, str(MATINS / "tools"))
import build_daily  # noqa: E402
import ordo_english as OE  # noqa: E402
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

ORATION_LA = re.compile(r"^(Commemoratio|Pro |Ad |Contra |de S\. Maria)")
ORATION_EN = re.compile(r"^(Commemoration|For |To |Against |Of the |Of St|Of Blessed|Collect )")

ABBR = [
    ("Beatæ Mariæ Virginis", "B.M.V."), ("Beatae Mariae Virginis", "B.M.V."), ("Ecclesiæ Doctoris", "Eccl. Doct."),
    ("Episcopi", "Ep."), ("Confessoris", "Conf."), ("Martyrum", "Mm."), ("Martyris", "M."),
    ("Virginis", "V."), ("Viduæ", "Vid."), ("Apostolorum", "App."), ("Apostoli", "Ap."), ("Abbatis", "Abb."),
    ("Papæ", "Pp."), ("Evangelistæ", "Evang."), ("Dominica", "Dom."), ("post Epiphaniam", "post Epiph."),
    ("Post Epiphaniam", "post Epiph."), ("Post Pentecosten", "post Pent."), ("post Pentecosten", "post Pent."),
    ("Post Pascha", "post Pascha"), ("infra Hebdomadam", "infra Hebd."), ("in Quadragesima", "Quadr."),
    ("Quadragesimæ", "Quadr."), ("Octavam", "Oct."), ("octavam", "Oct."), ("Feria Secunda", "Fer. II"),
    ("Feria Tertia", "Fer. III"), ("Feria Quarta", "Fer. IV"), ("Feria Quinta", "Fer. V"), ("Feria Sexta", "Fer. VI"),
    ("Feria", "Fer."), ("Quattuor Temporum", "Quat. Temp."), ("Sanctissimi", "SS."), ("Sanctæ", "S."),
    ("Domini Nostri Jesu Christi", "D.N.J.C."), ("Sociorum", "Soc."),
]

PRIVILEGED_OCTAVE = re.compile(
    r"infra [Oo]ctavam (Pasch|Pentecost|Epiphani)|in Albis|Quat+uor [Tt]emporum Pentecost|"
    r"[Oo]ctava (Pasch|Pentecost|Epiphani)"
)

_POLICY_CACHE = None


def load_cum_sanctissima():
    global _POLICY_CACHE
    if _POLICY_CACHE is None:
        if CUM_SANCTISSIMA_PATH.exists():
            _POLICY_CACHE = json.loads(CUM_SANCTISSIMA_PATH.read_text(encoding="utf-8"))
        else:
            _POLICY_CACHE = {"annex": {}, "saints": []}
    return _POLICY_CACHE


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


def parse_kalendar_marks(month_html_by_num):
    """{MM-DD: sorted list of DO kalendar markers} (*L1*, *L1 ex Commune*, *L1 Homilia*, *I*)."""
    out = {}
    for m, page in month_html_by_num.items():
        for tr in re.findall(r"(?is)<tr.*?</tr>", page or ""):
            cells = [clean_text(c) for c in re.findall(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>", tr)]
            if cells and cells[0].isdigit():
                row = " ".join(cells[1:])
                marks = sorted(set(re.findall(r"\*(L1(?: ex Commune| Homilia)?|I)\*", row)))
                if marks:
                    out[f"{int(m):02d}-{int(cells[0]):02d}"] = marks
    return out


# ------------------------------------------------------------------ breviarium formatting

def abbr(s):
    s = s or ""
    for a, b in ABBR:
        s = s.replace(a, b)
    s = re.sub(
        r"\s+[IVX]+\. (Januarii|Februarii|Martii|Aprilis|Maji|Junii|Julii|Augusti|Septembris|Octobris|"
        r"Novembris|Decembris)$",
        "",
        s,
    )
    return s.strip()


def same_title(a, b):
    words = lambda s: set(re.findall(r"[a-zæœ]{4,}", (s or "").lower()))
    A, B = words(a), words(b)
    return not A or not B or len(A & B) / len(A | B) >= 0.5


def sentences(parts):
    """Join clauses as sentences: one full stop each, capital at the start of each."""
    out = []
    for p in parts:
        p = (p or "").strip()
        if not p:
            continue
        p = p[0].upper() + p[1:]
        out.append(p if p.endswith(".") else p + ".")
    return " ".join(out)


def vespers_division(line):
    d = re.sub(r"^.*<br\s*/?>", "", line or "", flags=re.I).strip().rstrip(".")
    table = [
        (r"^Vespera de pr(?:ae|æ)cedenti; (?:commemoratio de|com\.)\s*sequenti", "Vesp. de praec., com. seq.",
         "Vespers of the day, commemoration of the following"),
        (r"^Vespera de sequenti; (?:commemoratio de|com\.)\s*pr(?:ae|æ)ced", "Vesp. de seq., com. praec.",
         "Vespers of the following, commemoration of the day"),
        (r"^A capitulo de sequenti; (?:commemoratio de|com\.)\s*pr(?:ae|æ)ced", "Vesp. a cap. de seq., com. praec.",
         "Vespers of the day to the chapter, then of the following; commemoration of the day"),
        (r"^Vespera de sequenti; nihil de pr(?:ae|æ)cedenti", "Vesp. de seq., nihil de praec.",
         "Vespers of the following, nothing of the day"),
        (r"^Vespera de pr(?:ae|æ)cedenti; nihil de sequenti", "Vesp. de praec., nihil de seq.",
         "Vespers of the day, nothing of the following"),
        (r"^Vespera de sequenti; [Cc]ommemoratio de off\. priv\. tantum", "Vesp. de seq., com. off. priv. tantum",
         "Vespers of the following; only the privileged office of the day commemorated"),
        (r"^Vespera de sequenti; Commemoratio Sanctorum hodiernorum tantum", "Vesp. de seq., com. Sanct. hod. tantum",
         "Vespers of the following; only today's saints commemorated"),
        (r"^Vespera de sequenti; Commemoratio Sanctorum tantum", "Vesp. de seq., com. Sanct. tantum",
         "Vespers of the following; only the saints commemorated"),
        (r"^Vespera de sequenti", "Vesp. de seq.", "Vespers of the following"),
        (r"^Vespera de Officio occurente, Commemoratio Sanctorum crastinorum tantum", "Vesp. de off. occ., com. Sanct. crast.",
         "Vespers of the day's office, commemoration of tomorrow's saints"),
        (r"^Vespera de Officio occurente; nihil de sequenti", "Vesp. de off. occ., nihil de seq.",
         "Vespers of the day's office, nothing of the following"),
        (r"^Vespera de Officio occurente", "Vesp. de off. occ.", "Vespers of the day's office"),
        (r"^Vespera de Tempore pr(?:ae|æ)cedenti; nihil de sequenti", "Vesp. de Temp., nihil de seq.",
         "Vespers of the season, nothing of the following"),
        (r"^Vespera de Tempore occurente; nihil de sequenti", "Vesp. de Temp., nihil de seq.",
         "Vespers of the season, nothing of the following"),
        (r"^Vespera de Tempore occurente", "Vesp. de Temp.", "Vespers of the season"),
        (r"^Commemoratio:", "Vesp. de off. occ.", "Vespers of the day"),
    ]
    for pat, la, en in table:
        if re.match(pat, d):
            return la, en
    return (abbr(d), d) if d else ("Vesp. de off. occ.", "Vespers of the day")


def _norm_cs(s):
    s = (s or "").replace("æ", "ae").replace("œ", "oe").replace("Æ", "Ae").replace("j", "i").replace("J", "I")
    return re.sub(r"\s+", " ", s)


def post1960_ad_lib(iso_date, weekday, office_la, rank_raw, winner):
    """Cum sanctissima (2020) ad lib. saint for divino-afflatu-1962, matching breviarium/ordo_build.py."""
    policy = load_cum_sanctissima()
    saint = next((s for s in policy.get("saints", []) if iso_date[5:] == s["date"]), None)
    if not saint:
        return None
    annex = any(_norm_cs(frag) in _norm_cs(office_la) for frag in policy.get("annex", {}).values())
    blocked = (
        weekday == 6
        or rank_raw.startswith(("Duplex I", "Duplex II", "Duplex majus"))
        or rank_raw.startswith("Feria privilegiata")
        or bool(re.search(r"Vigilia (I|II)\.?\s*classis", rank_raw))
        or bool(re.search(r"\b(I|II)\.?\s*ordinis", rank_raw))
        or bool(PRIVILEGED_OCTAVE.search(office_la))
        or annex
    )
    if blocked:
        no_comm = bool(re.search(r"in C(e|oe|œ)na Domini|in Parasceve|^Sabbato Sancto", office_la)) or (
            rank_raw.startswith("Duplex I")
            and ((winner or "").startswith("Tempora") or bool(re.search(r"In Nativitate Domini|In Epiphania Domini", office_la)))
        )
        if no_comm:
            return None
        return {
            "kind": "commemoration",
            "latin": f"Ad lib. com. {saint['la']} in Officio et Missa",
            "local": f"At choice, commem. {saint['en']} in the Office and at Mass",
        }
    sc_la, sc_en = OE.COLOUR[liturgical_color_latin(saint["la"])]
    return {
        "kind": "office",
        "latin": f"Ad lib. {saint['la']}, dupl., {sc_la}, {saint['commune_la']}, com. {abbr(office_la)}",
        "local": f"At choice, {saint['en']}, double, {sc_en}, {saint['commune_en']}, commemorating {translate_name(office_la)}",
    }


def translate_name(la, fallback_en="", names_map=None):
    """Translate a Latin office/commemoration title to clean English using ordo_english + paired map."""
    la_s = (la or "").strip()
    if not la_s:
        return fallback_en or ""
    t = OE.english_title(la_s) or OE.NAMES_EN.get(la_s)
    if t:
        return t
    if names_map and la_s in names_map:
        return _clean_st_prefix(names_map[la_s])
    if fallback_en and fallback_en.strip() and fallback_en.strip() != la_s:
        fb = fallback_en.strip()
        # DO's English files sometimes leave temporal headings in Latin — check ordo_english on it too
        t2 = OE.english_title(fb)
        if t2:
            return t2
        return _clean_st_prefix(fb)
    et = titles.english_title(la_s, la_s)
    if et != la_s:
        return et
    et2 = titles.english_tempora(la_s)
    if et2 != la_s:
        return et2
    return la_s


def _clean_st_prefix(s):
    return re.sub(
        r"^(Sts?|S|Ss|SS)\. ",
        lambda m: {"S": "St ", "St": "St ", "Sts": "SS ", "Ss": "SS ", "SS": "SS "}[m.group(1)],
        s,
    )


# ------------------------------------------------------------------ titles, ranks, colour

def officium_title(path, lang_dir, www_root=WWW):
    """Read [Officium] from a DO file, following @-references."""
    if not path:
        return ""
    for _ in range(4):
        p = Path(www_root) / "horas" / lang_dir / path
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


def liturgical_color_latin(name, weekday=None):
    """DO's liturgical_color() + 1911 exceptions. Returns Latin word (albus, ruber, ...)."""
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
    return c


def liturgical_color(name, weekday=None):
    return COLOR_LATIN_TO_EN[liturgical_color_latin(name, weekday)]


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
    if "greater feria" in low or "feria major" in low:
        return "Gr. feria"
    if "privileged feria" in low or "feria privilegiata" in low:
        return "Priv. feria"
    if "feria" in low:
        return "Feria"
    if "vigil" in low:
        return "Vigil"
    return r


def format_rank_pair(eng, raw_rank):
    """Return (rank_latin_abbr, rank_english, raw_latin_rank) using breviarium/ordo_english.rank()."""
    raw = (raw_rank or "").strip()
    if not raw:
        fields = [f.strip() for f in (eng.get("rank_field") or "").split("\n")[0].split(";;")]
        if len(fields) > 1:
            raw = normalise_rank(fields[1], fields[2] if len(fields) > 2 else "") or fields[1]
    # Normalize "Duplex I classis" -> "Duplex I. classis" for ordo_english.RANK regexes
    raw_dot = re.sub(r"\b(I{1,3}|IV)\s+(classis|ordinis)\b", r"\1. \2", raw)
    r_la, r_en = OE.rank(raw_dot)
    if r_en == raw_dot:
        # Handle 1960 / monastic / OP rank strings cleanly
        low = raw.lower()
        if "1st class" in low or "i class" in low or "i. class" in low:
            r_la, r_en = "I cl.", "I class"
        elif "2nd class" in low or "ii class" in low or "ii. class" in low:
            r_la, r_en = "II cl.", "II class"
        elif "3rd class" in low or "iii class" in low or "iii. class" in low:
            r_la, r_en = "III cl.", "III class"
        elif "4th class" in low or "iv class" in low or "iv. class" in low:
            r_la, r_en = "IV cl.", "IV class"
    return r_la, r_en, raw_dot


def build_day_record(
    iso_date,
    weekday,
    eng,
    pages,
    lang_code,
    lang_dir,
    www_root=WWW,
    marks=None,
    names_map=None,
    calendar_slug=None,
):
    """Assemble one canonical OrdoDay dict matching breviarium/pipeline/ordo_build.py."""
    lau = parse_hour(pages.get("Laudes", ""))
    ves = parse_hour(pages.get("Vespera", ""))
    pri = parse_hour(pages.get("Prima", ""))
    mat = parse_matins(pages.get("Matutinum", ""))
    mis = parse_mass(pages.get("Missa", ""))
    pri["quicumque"] = "Symbolum Athanasium" in pages.get("Prima", "")

    name_la, _, raw_rank = lau["headline"].partition("~")
    name_la = name_la.strip() or (eng.get("headline") or "").partition("~")[0].strip()
    rank_la, rank_en, raw_rank_dot = format_rank_pair(eng, raw_rank)

    local_raw = officium_title(eng.get("winner"), lang_dir, www_root)
    local_name = translate_name(name_la, local_raw, names_map) if lang_code == "en" else (local_raw or name_la)

    mname = mis["headline"].partition("~")[0].strip() or name_la
    col_key = liturgical_color_latin(mname, weekday)
    color = COLOR_LATIN_TO_EN[col_key]
    col_la, col_en = OE.COLOUR[col_key]
    major = raw_rank_dot.startswith(("Duplex I.", "Duplex II.")) or short_rank(rank_en) in ("I cl.", "II cl.") or weekday == 6

    # Merge day-local Latin->English commemoration pairs so single-day builds translate Last Gospel names too
    eff_names = dict(names_map or {})
    if lang_code == "en":
        for la_list, en_list in (
            (lau["comm_la"], lau["comm_local"]),
            (ves["comm_la"], ves["comm_local"]),
        ):
            if len(la_list) == len(en_list):
                for a, b in zip(la_list, en_list):
                    eff_names.setdefault(a, b)

    # Lauds commemorations
    comm_la = lau["comm_la"]
    comm_local_raw = lau["comm_local"]
    commemorations = []
    for i in range(max(len(comm_la), len(comm_local_raw))):
        la_item = comm_la[i] if i < len(comm_la) else comm_local_raw[i]
        fb_en = comm_local_raw[i] if i < len(comm_local_raw) else ""
        loc_item = translate_name(la_item, fb_en, eff_names) if lang_code == "en" else (fb_en or la_item)
        commemorations.append({"latin": la_item, "latin_abbr": abbr(la_item), "local": loc_item})

    # Office notes (matching ordo_build.py)
    la_parts, en_parts = [], []
    if commemorations:
        la_parts.append("Ad Laud. com. " + "; ".join(c["latin_abbr"] for c in commemorations))
        en_parts.append("At Lauds commem. " + "; ".join(c["local"] for c in commemorations))

    marks_list = sorted(set(marks or []))
    bits_la, bits_en = [], []
    if mat["lessons"] == 3 and not raw_rank_dot.startswith("Fer"):
        bits_la.append("3 lect.")
        bits_en.append("3 lessons")
    if "L1" in marks_list:
        bits_la.append("lect. I Noct. propr.")
        bits_en.append("1st-nocturn lessons proper")
    elif "L1 ex Commune" in marks_list and re.search(
        r"(ex|vide) C\d", (eng.get("rank_field") or "") + (eng.get("rule") or "")
    ):
        bits_la.append("lect. I Noct. de Comm.")
        bits_en.append("1st-nocturn lessons from the Common")
    elif "L1 Homilia" in marks_list:
        bits_la.append("lect. I Noct. Hom.")
        bits_en.append("1st-nocturn lessons a homily")
    if "I" in marks_list:
        bits_la.append("Init. lib.")
        bits_en.append("a book of Scripture begins")
    if mat["lessons"] == 9 and not mat["te_deum"]:
        bits_la.append("sine Te Deum")
        bits_en.append("no Te Deum")
    if pri["quicumque"]:
        bits_la.append("ad Primam Symb. Athan.")
        bits_en.append("Athanasian Creed at Prime")
    lauds_preces = bool(lau["preces"] or lau["preces_dom"])
    lauds_suffr = bool(lau["suffragium"])
    if lauds_preces:
        bits_la.append("Preces")
        bits_en.append("the preces")
    if lauds_suffr:
        bits_la.append("Suffr.")
        bits_en.append("the Suffrage")
    if bits_la:
        la_parts.append(", ".join(bits_la))
        en_parts.append(", ".join(bits_en))

    # Mass (matching ordo_build.py)
    mt = mis["headline"].partition("~")[0].strip()
    mass_title_la = abbr(mt) if (mt and not same_title(mt, name_la)) else ""
    mass_title_local = translate_name(mt, "", eff_names) if (mass_title_la and lang_code == "en") else mass_title_la
    mla, men = [], []
    if mass_title_la:
        mla.append(mass_title_la)
        men.append(mass_title_local)
    if mis["gloria"] is not None:
        mla.append("Gl." if mis["gloria"] else "sine Gl.")
        men.append("Gloria" if mis["gloria"] else "no Gloria")

    orations_la_fmt, orations_en_fmt = [], []
    for i, h in enumerate(mis["orations_la"], start=2):
        ola, oen, comm = OE.oration(h)
        if comm:
            ord_la = f"{OE.ORDINAL_LA.get(i, f'{i}a')} or. {abbr(comm)}"
            fb_en = mis["orations_local"][i - 2] if i - 2 < len(mis["orations_local"]) else ""
            fb_en = re.sub(r"^Commemoration(\s+of)?[:\s]*", "", fb_en).strip()
            ord_en = f"{OE.ORDINAL_EN.get(i, f'{i}th')} collect {translate_name(comm, fb_en, eff_names)}"
        else:
            ord_la = f"{OE.ORDINAL_LA.get(i, f'{i}a')} or. {ola}"
            ord_en = f"{OE.ORDINAL_EN.get(i, f'{i}th')} collect {oen}"
        orations_la_fmt.append(ord_la)
        orations_en_fmt.append(ord_en)
        mla.append(ord_la)
        men.append(ord_en)

    if mis["credo"]:
        mla.append("Cr.")
        men.append("Creed")

    pref_la, pref_en = ("", "")
    if mis["preface"]:
        pref_key = mis["preface"]
        pref_pair = OE.PREFACE.get(pref_key) or OE.PREFACE.get(pref_key.replace("æ", "ae").replace("œ", "oe"))
        if not pref_pair and pref_key == "de Dedicatione":
            pref_pair = OE.PREFACE.get("in Dedicatione Ecclesiae")
        pref_la, pref_en = pref_pair or (pref_key, pref_key)
        mla.append(f"Praef. {pref_la}")
        men.append(f"Preface {pref_en}")

    lg_la, lg_en = ("", "")
    if mis["last_gospel"]:
        lg = mis["last_gospel"]
        ref = re.search(r"((?:Joann|Joannes|Joh|Matt|Marc|Luc)\.? [\d:,\-; ]+)$", lg)
        who = lg[: ref.start()].strip() if ref else lg
        ref_str = ref.group(1).strip() if ref else ""
        lg_la = f"{abbr(who) + ' ' if who else ''}{f'({ref_str})' if ref_str else ''}".strip()
        lg_en = f"{translate_name(who, '', eff_names) + ' ' if who else ''}{f'({ref_str})' if ref_str else ''}".strip()
        mla.append(f"ult. Ev. {lg_la}")
        men.append(f"last Gospel {lg_en}")

    if mis["super_populum"]:
        mla.append("Or. super pop.")
        men.append("Oratio super populum")

    if mla:
        la_parts.append("Missa: " + ", ".join(mla))
        en_parts.append("Mass: " + "; ".join(men))

    # Vespers (matching ordo_build.py)
    v_la, v_en = vespers_division(eng.get("vespera_line") or "")
    ves_comms = []
    for i in range(max(len(ves["comm_la"]), len(ves["comm_local"]))):
        la_item = ves["comm_la"][i] if i < len(ves["comm_la"]) else ves["comm_local"][i]
        fb_en = ves["comm_local"][i] if i < len(ves["comm_local"]) else ""
        loc_item = translate_name(la_item, fb_en, eff_names) if lang_code == "en" else (fb_en or la_item)
        ves_comms.append({"latin": la_item, "latin_abbr": abbr(la_item), "local": loc_item})

    v_full_la, v_full_en = v_la, v_en
    if ves_comms:
        v_full_la += ("; com. " if "com." not in v_full_la else ": ") + "; ".join(c["latin_abbr"] for c in ves_comms)
        v_full_en += ("; commem. " if "commemoration" not in v_full_en else ": ") + "; ".join(c["local"] for c in ves_comms)
    ves_preces = bool(ves["preces"] or ves["preces_dom"])
    ves_suffr = bool(ves["suffragium"])
    v_extra_la = [w for w, on in (("Preces", ves_preces), ("Suffr.", ves_suffr)) if on]
    v_extra_en = [w for w, on in (("the preces", ves_preces), ("the Suffrage", ves_suffr)) if on]
    if v_extra_la:
        v_full_la += "; " + ", ".join(v_extra_la)
        v_full_en += "; " + ", ".join(v_extra_en)
    la_parts.append(v_full_la)
    en_parts.append(v_full_en)

    # Cum sanctissima ad lib. saints on divino-afflatu-1962
    ad_lib = None
    if calendar_slug == "divino-afflatu-1962":
        ad_lib = post1960_ad_lib(iso_date, weekday, name_la, raw_rank_dot, eng.get("winner") or "")
        if ad_lib:
            la_parts.insert(0, ad_lib["latin"])
            en_parts.insert(0, ad_lib["local"])

    return {
        "date": iso_date,
        "weekday": weekday,
        "major": major,
        "office": {
            "latin": name_la,
            "latin_abbr": abbr(name_la),
            "local": local_name,
            "file": eng.get("winner") or "",
        },
        "rank": rank_en,
        "rank_latin": rank_la,
        "rank_short": short_rank(rank_en or raw_rank_dot),
        "color": color,
        "color_latin": col_la,
        "color_local": col_en,
        "commemorations": commemorations,
        "marks": marks_list,
        "matins": mat,
        "lauds": {
            "preces": lauds_preces,
            "suffragium": lauds_suffr,
        },
        "prime": {
            "quicumque": bool(pri["quicumque"]),
        },
        "vespers": {
            "latin": v_full_la,
            "local": v_full_en,
            "division_latin": v_la,
            "division_local": v_en,
            "commemorations": ves_comms,
            "preces": ves_preces,
            "suffragium": ves_suffr,
        },
        "mass": {
            "title_la": mass_title_la,
            "title_local": mass_title_local,
            "gloria": mis["gloria"],
            "credo": mis["credo"],
            "orations_la": orations_la_fmt,
            "orations_local": orations_en_fmt,
            "preface_la": pref_la,
            "preface": pref_en,
            "last_gospel_la": lg_la,
            "last_gospel": lg_en,
            "super_populum": mis["super_populum"],
        },
        "ad_lib": ad_lib,
        "ordo": {
            "latin": " — ".join(p.strip() for p in la_parts if p.strip()),
            "english": sentences(en_parts),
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


def harvest_kalendar_months(version, year):
    """Run DO's kalendar.pl for months 1..12 to collect *L1* and *I* marks."""
    out = {}
    for m in range(1, 13):
        try:
            out[m] = run_cmd(
                ["perl", "kalendar.pl", f"version={version}", f"kmonth={m}", f"kyear={year}"],
                CGI / "horas",
            )
        except Exception:
            out[m] = ""
    return parse_kalendar_marks(out)


def build_names_map(pages_by_date, eng_by_mdy, lang_dir):
    """Build cross-year Latin->English name dictionary from paired DO headings (like breviarium Names)."""
    names = {}
    for d, pages in pages_by_date.items():
        for h in ("Laudes", "Vespera"):
            parsed = parse_hour(pages.get(h, ""))
            la, en = parsed["comm_la"], parsed["comm_local"]
            if len(la) == len(en):
                for a, b in zip(la, en):
                    names.setdefault(a, b)
        mdy = f"{d.month:02d}-{d.day:02d}-{d.year}"
        eng = eng_by_mdy.get(mdy) or {}
        off_en = officium_title(eng.get("winner"), lang_dir)
        off_la = parse_hour(pages.get("Laudes", ""))["headline"].partition("~")[0].strip()
        if off_la and off_en and not re.search(
            r"\b(post|infra|Feria|Dominica|Sabbato|Hebdomadam|Vigilia|Octava|Quattuor|Die)\b", off_en
        ):
            names.setdefault(off_la, off_en)
    return names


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
    marks_by_mmdd = harvest_kalendar_months(version, year)

    pages_by_date = {}
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(harvest_day_pages, version, lang_dir, d) for d in all_dates]
        for fut in cf.as_completed(futs):
            d, pages = fut.result()
            pages_by_date[d] = pages

    names_map = build_names_map(pages_by_date, eng_by_mdy, lang_dir) if lang_code == "en" else {}

    days_out = {}
    for d in all_dates:
        mdy = f"{d.month:02d}-{d.day:02d}-{d.year}"
        iso = d.isoformat()
        days_out[iso] = build_day_record(
            iso,
            d.weekday(),
            eng_by_mdy[mdy],
            pages_by_date[d],
            lang_code,
            lang_dir,
            marks=marks_by_mmdd.get(f"{d.month:02d}-{d.day:02d}", []),
            names_map=names_map,
            calendar_slug=calendar_slug,
        )

    ordered_days = {k: days_out[k] for k in sorted(days_out)}
    return {
        "schema": 2,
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
