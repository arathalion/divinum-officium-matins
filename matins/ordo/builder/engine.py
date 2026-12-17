"""Diff-day yearly Ordo + Matins builder and single-day on-demand calculator."""

import concurrent.futures as cf
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDO_DIR = HERE.parent
MATINS = ORDO_DIR.parent
REPO = MATINS.parent
ORDO_DAY_PL = ORDO_DIR / "ordo_day.pl"
HARVEST_PL = MATINS / "tools" / "harvest_day.pl"

sys.path.insert(0, str(ORDO_DIR))
sys.path.insert(0, str(MATINS / "daily"))
sys.path.insert(0, str(MATINS / "tools"))
import build_daily  # noqa: E402
import build_ordo  # noqa: E402
import gospels  # noqa: E402
import lessons as L  # noqa: E402

from .composer import IsolatedWorkspace, SpecError, spec_hash, validate_spec

CALENDARS = build_daily.CALENDARS
LANGUAGES = build_daily.LANGUAGES


def _run_cmd(cmd, cwd, env):
    r = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"command failed ({r.returncode}): {' '.join(cmd)}\n{r.stderr[:400]}")
    return r.stdout


def _workspace_env(tmpdir):
    return {
        **os.environ,
        "DIRECTORIUM_DATA_PATH": str(tmpdir / "web" / "www" / "Tabulae"),
        "DO_ENGINE_HORAS": str(tmpdir / "web" / "cgi-bin" / "horas"),
    }


def _harvest_ordo_day_batch(tmpdir, version, dates):
    ds = [f"{d.month:02d}-{d.day:02d}-{d.year}" for d in dates]
    env = _workspace_env(tmpdir)
    out = _run_cmd(["perl", str(ORDO_DAY_PL), str(tmpdir / "web" / "cgi-bin" / "horas"), version, *ds], tmpdir, env)
    records = {}
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        records[obj["date"]] = obj
    return records


def _harvest_day_pages(tmpdir, version, lang_dir, d):
    ds = f"{d.month:02d}-{d.day:02d}-{d.year}"
    env = _workspace_env(tmpdir)
    cgi = tmpdir / "web" / "cgi-bin"
    pages = {}
    for h in build_ordo.HOURS:
        pages[h] = _run_cmd(
            ["perl", "officium.pl", f"version={version}", f"date={ds}", f"command=pray{h}", "lang1=Latin", f"lang2={lang_dir}"],
            cgi / "horas",
            env,
        )
    pages["Missa"] = _run_cmd(
        ["perl", "missa.pl", f"version={version}", f"date={ds}", "command=praySanctaMissa", "lang1=Latin", f"lang2={lang_dir}"],
        cgi / "missa",
        env,
    )
    return pages


def _render_matins_day(tmpdir, version, cal_slug, cal_name, lang_code, lang_dir, d, corpus_titles):
    """Render one day's bilingual Matins DayDoc inside the isolated workspace."""
    env = _workspace_env(tmpdir)
    out = _run_cmd(
        ["perl", str(HARVEST_PL), d.strftime("%m-%d-%Y"), version, lang_dir],
        REPO,
        env,
    )
    day = json.loads(out)
    la_title, title, rank = build_daily.day_titles(day, corpus_titles, lang_code, cal_slug)
    comms = build_daily.commemorations(day, lang_code)
    pairs, vernacular = [], []
    for les in day["lessons"]:
        la = L.parse_lesson(les["latin"], "latin")
        local = L.parse_lesson(les["vernacular"], "english" if lang_code == "en" else "latin")
        if lang_code == "en":
            L.align_cites(la, local)
            L.align_responsory(la, local)
        gospels.complete(la, local if lang_code == "en" else None)
        if not build_daily.body_words(la) and not build_daily.body_words(local):
            continue
        brevis = les.get("kind")
        pairs.append((les["n"], la, local, brevis))
        vernacular.append((les["n"], local, brevis))
    if not pairs:
        return None
    m = day.get("martyrology") or {}
    mart_la = build_daily.parse_martyrology(m.get("latin"), "latin")
    mart_local = build_daily.parse_martyrology(m.get("vernacular"), "english" if lang_code == "en" else "latin")
    return {
        "date": d.isoformat(),
        "calendar": cal_slug,
        "lang": lang_code,
        "version": version,
        "title": {"latin": la_title, "local": title},
        "rank": rank,
        "commemorations": [{"latin": a, "local": b} for a, b in comms],
        "lessons": [
            dict(
                {"number": n, "latin": build_daily.api_text(la), "translation": build_daily.api_text(local)},
                **({"kind": {"brevis": "short", "unica": "single"}[brevis]} if brevis else {}),
            )
            for n, la, local, brevis in pairs
        ],
        "martyrology": {"latin": mart_la, "translation": mart_local} if (mart_la or mart_local) else None,
        "email": build_daily.render_email(day, la_title, title, rank, d, cal_name, vernacular, comms, mart_local),
        "page": build_daily.render_page(la_title, title, rank, d, pairs, lang_code, comms, (mart_la, mart_local)),
    }


def _day_signature(eng):
    """Decision signature from ordo_day.pl used to detect diff days."""
    return (
        eng.get("winner") or "",
        eng.get("comm_line") or "",
        tuple(eng.get("commemoentries") or []),
        eng.get("vespera_winner") or "",
        eng.get("vespera_line") or "",
    )


def find_diff_dates(base_by_mdy, custom_by_mdy, dates):
    """Return sorted ISO dates where custom differs from base."""
    diffs = []
    for d in dates:
        mdy = f"{d.month:02d}-{d.day:02d}-{d.year}"
        if _day_signature(base_by_mdy[mdy]) != _day_signature(custom_by_mdy[mdy]):
            diffs.append(d)
    return diffs


def load_base_ordo(base_dir, calendar_slug, lang_code, year):
    if not base_dir:
        return None
    p = Path(base_dir) / "base" / calendar_slug / lang_code / f"{year}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def build_single_day(
    raw_spec,
    iso_date,
    lang_code,
    catalog,
    include_readings=False,
    rules_version=None,
    repo_root=REPO,
):
    """Calculate the Ordo (and optionally Matins readings) for one specific date on demand."""
    if lang_code not in LANGUAGES:
        raise SpecError(f"unknown language: {lang_code}")
    try:
        d = datetime.date.fromisoformat(iso_date)
    except ValueError as exc:
        raise SpecError(f"invalid date (expected YYYY-MM-DD): {iso_date}") from exc
    if d.year < 1570 or d.year > 2200:
        raise SpecError("year must be between 1570 and 2200")

    spec = validate_spec(raw_spec, catalog)
    s_hash = spec_hash(spec)
    rv = rules_version or build_ordo.git_rules_version()
    lang_dir = LANGUAGES[lang_code][0]
    cal_slug = spec["base_calendar"]
    cal_name = CALENDARS[cal_slug][1]
    mdy = f"{d.month:02d}-{d.day:02d}-{d.year}"

    with IsolatedWorkspace(spec, catalog, repo_root=repo_root) as ws:
        transfers = ws.derive_transfers_for_year(d.year)
        base_eng = _harvest_ordo_day_batch(ws.tmpdir, ws.base_version, [d])[mdy]
        custom_eng = _harvest_ordo_day_batch(ws.tmpdir, ws.custom_version, [d])[mdy]
        pages = _harvest_day_pages(ws.tmpdir, ws.custom_version, lang_dir, d)
        day_rec = build_ordo.build_day_record(
            iso_date,
            d.weekday(),
            custom_eng,
            pages,
            lang_code,
            lang_dir,
            www_root=ws.tmpdir / "web" / "www",
            calendar_slug=cal_slug,
        )
        day_rec["differs_from_base"] = _day_signature(base_eng) != _day_signature(custom_eng)

        readings = None
        if include_readings:
            corpus_titles = build_daily.load_corpus_titles()
            readings = _render_matins_day(
                ws.tmpdir, ws.custom_version, cal_slug, cal_name, lang_code, lang_dir, d, corpus_titles
            )

    out = {
        "rules_version": rv,
        "spec": spec,
        "spec_hash": s_hash,
        "date": iso_date,
        "calendar": cal_slug,
        "calendar_name": cal_name,
        "lang": lang_code,
        "transfers_applied": transfers,
        "day": day_rec,
    }
    if include_readings:
        out["readings"] = readings
    return out


def build_profile_year(
    raw_spec,
    year,
    lang_code,
    catalog,
    base_ordo_dir=None,
    include_readings=True,
    workers=2,
    rules_version=None,
    repo_root=REPO,
):
    """Build a full-year Ordo + diff-day Matins readings for a custom profile spec."""
    if lang_code not in LANGUAGES:
        raise SpecError(f"unknown language: {lang_code}")
    if not isinstance(year, int) or year < 1570 or year > 2200:
        raise SpecError("year must be an integer between 1570 and 2200")

    spec = validate_spec(raw_spec, catalog)
    s_hash = spec_hash(spec)
    rv = rules_version or build_ordo.git_rules_version()
    lang_dir = LANGUAGES[lang_code][0]
    cal_slug = spec["base_calendar"]
    cal_name = CALENDARS[cal_slug][1]
    all_dates = list(build_ordo.year_dates(year))

    base_doc = load_base_ordo(base_ordo_dir, cal_slug, lang_code, year)

    with IsolatedWorkspace(spec, catalog, repo_root=repo_root) as ws:
        transfers = ws.derive_transfers_for_year(year)
        base_by_mdy = _harvest_ordo_day_batch(ws.tmpdir, ws.base_version, all_dates)
        custom_by_mdy = _harvest_ordo_day_batch(ws.tmpdir, ws.custom_version, all_dates)
        diff_dates = find_diff_dates(base_by_mdy, custom_by_mdy, all_dates)
        diff_iso_set = {d.isoformat() for d in diff_dates}

        # If we have a prebuilt base OrdoYearDoc, only render full Hour/Mass pages for diff dates;
        # otherwise render all 365/366 days cleanly.
        render_dates = diff_dates if base_doc is not None else all_dates
        rendered_days = dict(base_doc["days"]) if base_doc is not None else {}

        def render_ordo_one(d):
            mdy = f"{d.month:02d}-{d.day:02d}-{d.year}"
            iso = d.isoformat()
            pages = _harvest_day_pages(ws.tmpdir, ws.custom_version, lang_dir, d)
            rec = build_ordo.build_day_record(
                iso,
                d.weekday(),
                custom_by_mdy[mdy],
                pages,
                lang_code,
                lang_dir,
                www_root=ws.tmpdir / "web" / "www",
                calendar_slug=cal_slug,
            )
            rec["differs_from_base"] = iso in diff_iso_set
            return iso, rec

        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            for iso, rec in ex.map(render_ordo_one, render_dates):
                rendered_days[iso] = rec

        # Ensure every unchanged day explicitly carries differs_from_base = False
        for iso, rec in rendered_days.items():
            if "differs_from_base" not in rec:
                rec["differs_from_base"] = iso in diff_iso_set

        readings_out = {}
        if include_readings and diff_dates:
            corpus_titles = build_daily.load_corpus_titles()

            def render_matins_one(d):
                return d.isoformat(), _render_matins_day(
                    ws.tmpdir, ws.custom_version, cal_slug, cal_name, lang_code, lang_dir, d, corpus_titles
                )

            with cf.ThreadPoolExecutor(max_workers=workers) as ex:
                for iso, doc in ex.map(render_matins_one, diff_dates):
                    if doc is not None:
                        readings_out[iso] = doc

    ordered_days = {k: rendered_days[k] for k in sorted(rendered_days)}
    ordo_doc = {
        "schema": 2,
        "year": year,
        "calendar": cal_slug,
        "calendar_name": cal_name,
        "lang": lang_code,
        "rules_version": rv,
        "spec_hash": s_hash,
        "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "days": ordered_days,
    }
    return {
        "rules_version": rv,
        "spec": spec,
        "spec_hash": s_hash,
        "year": year,
        "transfers_applied": transfers,
        "diff_dates": [d.isoformat() for d in diff_dates],
        "used_prebuilt_base": base_doc is not None,
        "ordo": ordo_doc,
        "readings": readings_out,
    }
