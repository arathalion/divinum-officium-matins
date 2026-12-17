#!/usr/bin/env python3
"""Stateless HTTP API for matutinum.org's private Ordo & diff-day Matins builder.

Endpoints:
  GET  /healthz       Liveness & rules_version
  GET  /v1/catalog    Curated dioceses, orders, supplements, and titular catalog
  POST /v1/day        On-demand Ordo (and optional Matins readings) for one date + spec
  POST /v1/build      Full-year Ordo + diff-day Matins readings for a profile spec

Environment:
  BUILDER_SECRET      Required Bearer token for /v1/* endpoints (refuses /v1/* if unset)
  BUILDER_PORT        Listen port (default: 8080)
  BUILDER_HOST        Bind host (default: 0.0.0.0)
  BASE_ORDO_DIR       Optional dir with prebuilt base/<cal>/<lang>/<year>.json
  MAX_CONCURRENCY     Max parallel builds (default: 2)
  BUILD_WORKERS       Per-build Perl worker threads (default: 2)
"""

import hmac
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDO_DIR = HERE.parent
MATINS = ORDO_DIR.parent
REPO = MATINS.parent
sys.path.insert(0, str(ORDO_DIR))

import build_ordo  # noqa: E402
from builder.catalog import load_catalog, public_catalog_view  # noqa: E402
from builder.composer import SpecError  # noqa: E402
from builder.engine import build_profile_year, build_single_day  # noqa: E402

MAX_BODY_BYTES = 64 * 1024


class BuilderApp:
    def __init__(self):
        self.secret = os.environ.get("BUILDER_SECRET", "")
        self.base_ordo_dir = os.environ.get("BASE_ORDO_DIR") or None
        self.workers = int(os.environ.get("BUILD_WORKERS", "2"))
        self.sem = threading.Semaphore(int(os.environ.get("MAX_CONCURRENCY", "2")))
        self.rules_version = os.environ.get("RULES_VERSION") or build_ordo.git_rules_version()
        self.catalog = load_catalog(REPO / "web" / "www")
        self.catalog_public = public_catalog_view(self.catalog)

    def authorized(self, auth_header):
        if not self.secret:
            return False
        prefix = "Bearer "
        if not auth_header or not auth_header.startswith(prefix):
            return False
        given = auth_header[len(prefix) :].encode("utf-8")
        expected = self.secret.encode("utf-8")
        return hmac.compare_digest(given, expected)


def make_handler(app: BuilderApp):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            sys.stderr.write(f"[builder] {self.address_string()} - {fmt % args}\n")

        def send_json(self, status, payload):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def read_json(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise SpecError("invalid Content-Length") from exc
            if length <= 0 or length > MAX_BODY_BYTES:
                raise SpecError("request body missing or too large")
            raw = self.rfile.read(length)
            try:
                return json.loads(raw.decode("utf-8"))
            except Exception as exc:
                raise SpecError("invalid JSON body") from exc

        def do_GET(self):
            path = self.path.split("?", 1)[0].rstrip("/") or "/"
            if path == "/healthz":
                return self.send_json(
                    200,
                    {
                        "ok": True,
                        "rules_version": app.rules_version,
                        "calendars": list(build_ordo.CALENDARS.keys()),
                        "titular_count": len(app.catalog["titulars"]),
                    },
                )
            if path == "/v1/catalog":
                if not app.authorized(self.headers.get("Authorization")):
                    return self.send_json(401, {"error": "unauthorized"})
                return self.send_json(
                    200,
                    {"rules_version": app.rules_version, **app.catalog_public},
                )
            return self.send_json(404, {"error": "not found"})

        def do_POST(self):
            path = self.path.split("?", 1)[0].rstrip("/")
            if path not in ("/v1/day", "/v1/build"):
                return self.send_json(404, {"error": "not found"})
            if not app.authorized(self.headers.get("Authorization")):
                return self.send_json(401, {"error": "unauthorized"})

            try:
                body = self.read_json()
            except SpecError as exc:
                return self.send_json(400, {"error": str(exc)})

            if not app.sem.acquire(blocking=False):
                return self.send_json(429, {"error": "builder busy, please retry shortly"})
            try:
                if path == "/v1/day":
                    result = build_single_day(
                        body.get("spec"),
                        body.get("date", ""),
                        body.get("lang", "en"),
                        app.catalog,
                        include_readings=bool(body.get("include_readings", False)),
                        rules_version=app.rules_version,
                    )
                    return self.send_json(200, result)

                result = build_profile_year(
                    body.get("spec"),
                    body.get("year"),
                    body.get("lang", "en"),
                    app.catalog,
                    base_ordo_dir=app.base_ordo_dir,
                    include_readings=bool(body.get("include_readings", True)),
                    workers=app.workers,
                    rules_version=app.rules_version,
                )
                return self.send_json(200, result)
            except SpecError as exc:
                return self.send_json(400, {"error": str(exc)})
            except Exception as exc:
                sys.stderr.write(f"[builder] error on {path}: {exc!r}\n")
                return self.send_json(500, {"error": "internal build error"})
            finally:
                app.sem.release()

    return Handler


def main():
    host = os.environ.get("BUILDER_HOST", "0.0.0.0")
    port = int(os.environ.get("BUILDER_PORT") or os.environ.get("PORT") or "8080")
    app = BuilderApp()
    server = ThreadingHTTPServer((host, port), make_handler(app))
    print(f"matutinum-ordo-builder listening on {host}:{port} (rules={app.rules_version})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
