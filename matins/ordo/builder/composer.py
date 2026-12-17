"""Multi-layer profile validation, Tit. II feast ordering, and isolated DO workspace."""

import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDO_DIR = HERE.parent
MATINS = ORDO_DIR.parent
REPO = MATINS.parent

import sys
sys.path.insert(0, str(MATINS / "daily"))
import build_daily  # noqa: E402

CALENDARS = build_daily.CALENDARS
MMDD_RE = re.compile(r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")

DIGNITY_ORDER = {
    "lord": 6,
    "bvm": 5,
    "angel": 4,
    "john_baptist": 3,
    "joseph": 2,
    "apostle": 1,
    "other": 0,
}

PROPRIETY_ORDER = {
    "proper": 2,
    "universal": 1,
    "indult": 0,
}


class SpecError(ValueError):
    """Raised when a profile spec is invalid or references an unknown catalog entry."""


def _check_mmdd(val, field):
    if not isinstance(val, str) or not MMDD_RE.match(val):
        raise SpecError(f"{field} must be MM-DD")
    m, d = int(val[:2]), int(val[3:])
    try:
        datetime.date(2024, m, d)  # leap year validates 02-29 too
    except ValueError as exc:
        raise SpecError(f"invalid calendar date for {field}: {val}") from exc
    return val


def validate_spec(raw, catalog):
    """Validate and canonicalize a profile spec against curated catalogs."""
    if not isinstance(raw, dict):
        raise SpecError("spec must be an object")

    mode = raw.get("mode", "diocesan")
    if mode not in ("diocesan", "order"):
        raise SpecError("mode must be 'diocesan' or 'order'")

    base_calendar = raw.get("base_calendar") or ("1954" if mode == "diocesan" else "monastic-1930")
    if base_calendar not in CALENDARS:
        raise SpecError(f"unknown base_calendar: {base_calendar}")

    country = raw.get("country") or None
    diocese = raw.get("diocese") or None
    order = raw.get("order") or None
    congregation = raw.get("congregation") or None
    order_attachment = raw.get("order_attachment") or None

    if mode == "diocesan":
        if diocese:
            if diocese not in catalog["dioceses"]:
                raise SpecError(f"unknown diocese: {diocese}")
            country = catalog["dioceses"][diocese]["country"]
        elif country and country not in catalog["countries"]:
            raise SpecError(f"unknown country: {country}")
        if order_attachment and order_attachment not in catalog["order_attachments"]:
            raise SpecError(f"unknown order_attachment: {order_attachment}")
        order = None
        congregation = None
    else:
        if not order or order not in catalog["orders"]:
            raise SpecError(f"unknown order: {order}")
        order_meta = catalog["orders"][order]
        if base_calendar not in order_meta["base_calendars"]:
            base_calendar = order_meta["base_calendars"][0]
        if congregation:
            if congregation not in order_meta["congregations"]:
                raise SpecError(f"unknown congregation {congregation} for order {order}")
            override = order_meta["congregations"][congregation].get("base_override")
            if override and override in CALENDARS:
                base_calendar = override
        else:
            congregation = "general"
        if country and country not in catalog["countries"]:
            raise SpecError(f"unknown country: {country}")
        diocese = None
        order_attachment = None

    dedication = None
    raw_ded = raw.get("dedication")
    if raw_ded:
        if not isinstance(raw_ded, dict):
            raise SpecError("dedication must be an object")
        consecrated = bool(raw_ded.get("consecrated", False))
        if consecrated:
            dedication = {
                "date": _check_mmdd(raw_ded.get("date"), "dedication.date"),
                "consecrated": True,
            }

    def parse_slot(slot_name):
        slot = raw.get(slot_name)
        if not slot:
            return None
        if not isinstance(slot, dict):
            raise SpecError(f"{slot_name} must be an object")
        cid = slot.get("catalog_id")
        if cid not in catalog["titulars"]:
            raise SpecError(f"unknown {slot_name}.catalog_id: {cid}")
        date_val = _check_mmdd(slot["date"], f"{slot_name}.date") if slot.get("date") else catalog["titulars"][cid]["date"]
        return {"catalog_id": cid, "date": date_val}

    titular = parse_slot("titular")
    principal_patron = parse_slot("principal_patron")

    return {
        "schema": 1,
        "mode": mode,
        "base_calendar": base_calendar,
        "country": country,
        "diocese": diocese,
        "order": order,
        "congregation": congregation,
        "order_attachment": order_attachment,
        "dedication": dedication,
        "titular": titular,
        "principal_patron": principal_patron,
    }


def spec_hash(canonical_spec):
    payload = json.dumps(canonical_spec, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:24]


def collect_feasts(spec, catalog):
    """Expand a canonical profile spec into an ordered list of particular feasts."""
    feasts = []

    if spec["mode"] == "diocesan":
        if spec["country"]:
            for f in catalog["countries"][spec["country"]]["feasts"]:
                feasts.append({**f, "layer": "country"})
        if spec["diocese"]:
            for f in catalog["dioceses"][spec["diocese"]]["feasts"]:
                feasts.append({**f, "layer": "diocese"})
        if spec["order_attachment"]:
            for f in catalog["order_attachments"][spec["order_attachment"]]["feasts"]:
                feasts.append({**f, "layer": "order_attachment"})
    else:
        order_meta = catalog["orders"][spec["order"]]
        cong = order_meta["congregations"].get(spec["congregation"] or "general")
        if cong:
            for f in cong.get("feasts") or []:
                feasts.append({**f, "layer": "congregation"})

    if spec["principal_patron"]:
        entry = catalog["titulars"][spec["principal_patron"]["catalog_id"]]
        feasts.append({
            "id": "patron",
            "date": spec["principal_patron"]["date"],
            "latin": entry["latin"],
            "local": entry["local"],
            "rank_num": 6,
            "rank_latin": "Duplex I classis cum Octava communi",
            "dignity": entry["dignity"],
            "proprium": True,
            "octave": "common",
            "inherit": entry.get("inherit"),
            "common": entry["common"],
            "layer": "principal_patron",
        })

    if spec["titular"]:
        entry = catalog["titulars"][spec["titular"]["catalog_id"]]
        feasts.append({
            "id": "titular",
            "date": spec["titular"]["date"],
            "latin": entry["latin"],
            "local": entry["local"],
            "rank_num": 6,
            "rank_latin": "Duplex I classis cum Octava communi",
            "dignity": entry["dignity"],
            "proprium": True,
            "octave": "common",
            "inherit": entry.get("inherit"),
            "common": entry["common"],
            "layer": "titular",
        })

    if spec["dedication"] and spec["dedication"].get("consecrated"):
        feasts.append({
            "id": "dedication",
            "date": spec["dedication"]["date"],
            "latin": "In Anniversario Dedicationis Ecclesiae",
            "local": "Anniversary of the Dedication of the Church",
            "rank_num": 6,
            "rank_latin": "Duplex I classis cum Octava communi",
            "dignity": "lord",
            "proprium": True,
            "octave": "common",
            "common": "C8",
            "layer": "dedication",
        })

    return feasts


def feast_sort_key(rank_num, dignity, propriety):
    """1942 Rubricae Tit. II De Festorum praestantia sort key (higher wins)."""
    return (
        int(rank_num),
        DIGNITY_ORDER.get(dignity, 0),
        PROPRIETY_ORDER.get(propriety, 1),
    )


def easter_date(year):
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    return datetime.date(year, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)


def _load_effective_kalendar(tabulae_dir, version_name):
    """Resolve effective Kalendaria day lines across Tabulae/data.txt inheritance."""
    data_lines = (Path(tabulae_dir) / "data.txt").read_text(encoding="utf-8").splitlines()[1:]
    meta = {}
    for line in data_lines:
        if not line.strip() or line.strip().startswith("#"):
            continue
        parts = line.split(",")
        if len(parts) >= 2:
            meta[parts[0]] = {
                "kal": parts[1],
                "tra": parts[2] if len(parts) > 2 else "",
                "str": parts[3] if len(parts) > 3 else "",
                "base": parts[4] if len(parts) > 4 else "",
                "tbase": parts[5] if len(parts) > 5 else "",
            }

    chain = []
    cur = version_name
    while cur and cur in meta and cur not in chain:
        chain.append(cur)
        cur = meta[cur]["base"]

    days = {}
    for v in reversed(chain):
        kf = Path(tabulae_dir) / "Kalendaria" / f"{meta[v]['kal']}.txt"
        if not kf.exists():
            continue
        for line in kf.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line and not line.startswith("#") and not line.startswith("*"):
                mmdd, rest = line.split("=", 1)
                if MMDD_RE.match(mmdd.strip()):
                    days[mmdd.strip()] = rest.strip()
    return days, meta


def _parse_kal_entries(rest):
    """Parse '05-31~05-31o=Name1=5=Name2=1=' into list of (file_id, name, rank_num)."""
    parts = rest.split("=")
    if not parts or not parts[0]:
        return []
    files = [f for f in parts[0].split("~") if f]
    out = []
    for idx, f in enumerate(files):
        name = parts[1 + 2 * idx] if 1 + 2 * idx < len(parts) else f
        rk_s = parts[2 + 2 * idx] if 2 + 2 * idx < len(parts) else "3"
        try:
            rk = float(rk_s)
        except ValueError:
            rk = 3.0
        out.append({"file": f, "name": name, "rank": rk, "propriety": "universal"})
    return out


def _format_kal_entries(entries):
    files = "~".join(e["file"] for e in entries)
    tail = "".join(f"={e['name']}={e['rank']:g}" for e in entries)
    return f"{files}{tail}="


def _render_office_file(feast, lang):
    """Generate a minimal valid DO Sancti office file."""
    title = feast["latin"] if lang == "Latin" else (feast.get("local") or feast["latin"])
    common = feast.get("common") or "C5"
    rank_num = feast["rank_num"]
    rank_latin = feast["rank_latin"]
    inherit = feast.get("inherit")
    lines = [
        "[Officium]",
        title,
        "",
        "[Rank]",
        f"{feast['latin']};;{rank_latin};;{rank_num};;vide {common}",
        "",
        "[Rule]",
        f"vide {common};",
        "9 lectiones",
    ]
    if inherit:
        lines.insert(0, f"@{inherit}")
        lines.insert(1, "")
    return "\n".join(lines) + "\n"


def splice_feasts_into_day(existing_rest, new_feasts, infer_dignity_fn):
    """Insert particular feasts into an existing Kalendaria day line by Tit. II precedence."""
    entries = _parse_kal_entries(existing_rest) if existing_rest else []
    for e in entries:
        e["dignity"] = infer_dignity_fn(e["name"])

    for f in new_feasts:
        fid = f["do_file"]
        # Replace same-file entry if already present (e.g., promoting an existing saint to I class)
        entries = [e for e in entries if e["file"] != fid and e["file"] != f.get("replaces_file")]
        prop = "proper" if f.get("proprium") else "indult"
        new_entry = {
            "file": fid,
            "name": f["latin"],
            "rank": float(f["rank_num"]),
            "dignity": f.get("dignity", "other"),
            "propriety": prop,
        }
        new_key = feast_sort_key(new_entry["rank"], new_entry["dignity"], new_entry["propriety"])
        inserted = False
        for i, cur in enumerate(entries):
            cur_key = feast_sort_key(cur["rank"], cur["dignity"], cur["propriety"])
            if new_key > cur_key:
                entries.insert(i, new_entry)
                inserted = True
                break
        if not inserted:
            entries.append(new_entry)

    return _format_kal_entries(entries)


class IsolatedWorkspace:
    """Per-build isolated Divinum Officium tree in tmpfs with custom profile overlay."""

    def __init__(self, spec, catalog, repo_root=REPO):
        self.spec = spec
        self.catalog = catalog
        self.repo_root = Path(repo_root)
        self.tag = "c" + spec_hash(spec)[:10]
        self.base_version = CALENDARS[spec["base_calendar"]][0]
        self.custom_version = f"{self.base_version} - Custom {self.tag}"
        self.tmpdir = None
        self.feasts = collect_feasts(spec, catalog)

    def __enter__(self):
        self.tmpdir = Path(tempfile.mkdtemp(prefix=f"ordo-{self.tag}-"))
        web = self.tmpdir / "web"
        src_web = self.repo_root / "web"

        # Copy cgi-bin (~1.2 MB) so FindBin resolves $Bin inside tmpdir
        shutil.copytree(src_web / "cgi-bin", web / "cgi-bin")

        # Copy Tabulae (~250 KB) so Kalendaria, data.txt, Transfer are isolated
        shutil.copytree(src_web / "www" / "Tabulae", web / "www" / "Tabulae")

        # Shallow-symlink www/horas and www/missa so only Sancti/ takes new overlay files
        for area in ("horas", "missa"):
            dst_area = web / "www" / area
            src_area = src_web / "www" / area
            dst_area.mkdir(parents=True, exist_ok=True)
            for item in src_area.iterdir():
                if item.name.endswith(".dialog"):
                    shutil.copy2(item, dst_area / item.name)
                elif item.name in ("Latin", "English") and item.is_dir():
                    dst_lang = dst_area / item.name
                    dst_lang.mkdir(parents=True, exist_ok=True)
                    for sub in item.iterdir():
                        if sub.name in ("Sancti", "SanctiM", "SanctiOP", "SanctiCist") and sub.is_dir():
                            dst_sancti = dst_lang / sub.name
                            dst_sancti.mkdir(parents=True, exist_ok=True)
                            for sf in sub.iterdir():
                                os.symlink(sf, dst_sancti / sf.name)
                        else:
                            os.symlink(sub, dst_lang / sub.name)
                else:
                    os.symlink(item, dst_area / item.name)

        self._apply_overlay(web)
        return self

    def _apply_overlay(self, web):
        from .catalog import infer_dignity

        tabulae = web / "www" / "Tabulae"
        eff_days, _ = _load_effective_kalendar(tabulae, self.base_version)

        sancti_dirs = ["Sancti"]
        if re.search(r"Cisterciensis", self.base_version):
            sancti_dirs.append("SanctiCist")
        elif self.base_version.startswith("Monastic"):
            sancti_dirs.append("SanctiM")
        elif self.base_version.startswith("Ordo Praedicatorum"):
            sancti_dirs.append("SanctiOP")

        by_date = {}
        for f in self.feasts:
            mmdd = f["date"]
            do_file = f"{mmdd}x-{f['id']}"
            replaces = None
            if f.get("inherit") and f["inherit"].startswith("Sancti/"):
                inh_stem = f["inherit"].split("/", 1)[1]
                if inh_stem.startswith(mmdd):
                    replaces = inh_stem
            f_copy = {**f, "do_file": do_file, "replaces_file": replaces}
            by_date.setdefault(mmdd, []).append(f_copy)

            # Write office & Mass overlay files for Latin and English
            for lang in ("Latin", "English"):
                office_body = _render_office_file(f_copy, lang)
                for area in ("horas", "missa"):
                    for sdir in sancti_dirs:
                        folder = web / "www" / area / lang / sdir
                        if not folder.is_dir():
                            continue
                        target = folder / f"{do_file}.txt"
                        if target.is_symlink():
                            target.unlink()
                        target.write_text(office_body, encoding="utf-8")

        # Write Kalendaria/<tag>.txt with only overridden days
        kal_lines = [f"# Custom profile {self.tag} based on {self.base_version}"]
        for mmdd in sorted(by_date):
            kal_lines.append(f"{mmdd}={splice_feasts_into_day(eff_days.get(mmdd, ''), by_date[mmdd], infer_dignity)}")
        (tabulae / "Kalendaria" / f"{self.tag}.txt").write_text("\n".join(kal_lines) + "\n", encoding="utf-8")

        # Register custom version in Tabulae/data.txt and dialogs
        data_txt = tabulae / "data.txt"
        existing_data = data_txt.read_text(encoding="utf-8")
        if not existing_data.endswith("\n"):
            existing_data += "\n"
        existing_data += f"{self.custom_version},{self.tag},{self.tag},{self.tag},{self.base_version},{self.base_version}\n"
        data_txt.write_text(existing_data, encoding="utf-8")

        for dialog_rel in ("www/horas/horas.dialog", "www/missa/missa.dialog"):
            dp = web / dialog_rel
            if dp.exists():
                txt = dp.read_text(encoding="utf-8")

                def _update_versions(m):
                    # Strip UI display prefixes (Label/RealName -> RealName) so
                    # RunTimeOptions::unequivocal exact-matches both base & custom versions.
                    items = [v.split("/")[-1].strip() for v in m.group(1).split(",") if v.strip()]
                    if self.base_version not in items:
                        items.append(self.base_version)
                    items.append(self.custom_version)
                    return "[versions]\n" + ",".join(items)

                txt = re.sub(r"\[versions\]\n([^\n]+)", _update_versions, txt, count=1)
                dp.write_text(txt, encoding="utf-8")

    def derive_transfers_for_year(self, year):
        """Derive any new transfer lines needed for `year` using DO's createTransferTables.pl."""
        if not self.feasts:
            return []
        admin_dir = self.tmpdir / "web" / "cgi-bin" / "admin"
        tabulae = self.tmpdir / "web" / "www" / "Tabulae"
        env = {**os.environ, "DIRECTORIUM_DATA_PATH": str(tabulae)}

        # Find version index in horas.dialog [versions]
        dialog_txt = (self.tmpdir / "web" / "www" / "horas" / "horas.dialog").read_text(encoding="utf-8")
        m = re.search(r"\[versions\]\n([^\n]+)", dialog_txt)
        if not m:
            return []
        versions = [v.split("/")[-1].strip() for v in m.group(1).split(",")]
        try:
            custom_idx = versions.index(self.custom_version) + 1
            base_idx = versions.index(self.base_version) + 1
        except ValueError:
            return []

        def run_gen(idx):
            r = subprocess.run(
                ["perl", "createTransferTables.pl", "Generale", str(year), str(idx)],
                cwd=str(admin_dir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if r.returncode != 0:
                return []
            lines, go, seen = [], False, 0
            for line in r.stdout.splitlines():
                if line.startswith("Transfer Table Di"):
                    seen += 1
                    go = seen >= 2
                    continue
                if go and ";;" in line:
                    lines.append(line.strip())
            return lines

        base_lines = {re.sub(r";;.*", "", l) for l in run_gen(base_idx)}
        custom_lines = run_gen(custom_idx)
        keep = [l for l in custom_lines if re.sub(r";;.*", "", l) not in base_lines]

        if keep:
            e = easter_date(year)
            mmdd = f"{e.month}{e.day:02d}"
            tf = tabulae / "Transfer" / f"{mmdd}.txt"
            existing = tf.read_text(encoding="utf-8") if tf.exists() else ""
            if existing and not existing.endswith("\n"):
                existing += "\n"
            # Tag each line with our custom tag so it only applies to self.custom_version
            tagged = [re.sub(r";;.*", f";;{self.tag}", l) for l in keep]
            tf.write_text(existing + "\n".join(tagged) + "\n", encoding="utf-8")
            return tagged
        return []

    def __exit__(self, exc_type, exc, tb):
        if self.tmpdir and self.tmpdir.exists():
            shutil.rmtree(self.tmpdir, ignore_errors=True)
