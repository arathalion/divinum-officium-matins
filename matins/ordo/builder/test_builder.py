import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDO_DIR = HERE.parent
REPO = ORDO_DIR.parent.parent
sys.path.insert(0, str(ORDO_DIR))

from builder.catalog import infer_dignity, load_catalog, public_catalog_view  # noqa: E402
from builder.composer import (  # noqa: E402
    IsolatedWorkspace,
    SpecError,
    collect_feasts,
    spec_hash,
    splice_feasts_into_day,
    validate_spec,
)


class TestBuilder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog(REPO / "web" / "www")

    def test_catalog_loads_titulars(self):
        self.assertGreater(len(self.catalog["titulars"]), 200)
        pub = public_catalog_view(self.catalog)
        self.assertIn("us-st-louis", pub["dioceses"])
        self.assertIn("benedictine", pub["orders"])
        self.assertIn("dominican", pub["orders"])
        self.assertIn("benedictine-oblate", pub["order_attachments"])
        self.assertIn("dominican-tertiary", pub["order_attachments"])

    def test_validate_diocesan_and_order_specs(self):
        s1 = validate_spec(
            {
                "mode": "diocesan",
                "base_calendar": "divino-afflatu-1962",
                "diocese": "us-st-louis",
                "order_attachment": "benedictine-oblate",
                "dedication": {"date": "12-15", "consecrated": True},
                "titular": {"catalog_id": "Special/guadalupe"},
            },
            self.catalog,
        )
        self.assertEqual(s1["country"], "us")
        self.assertEqual(s1["titular"]["date"], "12-12")
        self.assertEqual(s1["dedication"], {"date": "12-15", "consecrated": True})

        # Unconsecrated church does not keep Dedication anniversary
        s2 = validate_spec(
            {"mode": "diocesan", "dedication": {"date": "12-15", "consecrated": False}},
            self.catalog,
        )
        self.assertIsNone(s2["dedication"])

        # Order mode with congregation base override
        s3 = validate_spec(
            {"mode": "order", "order": "benedictine", "congregation": "barroux"},
            self.catalog,
        )
        self.assertEqual(s3["base_calendar"], "monastic-1963-barroux")
        self.assertIsNone(s3["diocese"])

        # Reject bad inputs
        with self.assertRaises(SpecError):
            validate_spec({"mode": "diocesan", "diocese": "unknown-place"}, self.catalog)
        with self.assertRaises(SpecError):
            validate_spec({"mode": "diocesan", "dedication": {"date": "02-31", "consecrated": True}}, self.catalog)
        with self.assertRaises(SpecError):
            validate_spec({"mode": "diocesan", "titular": {"catalog_id": "../etc/passwd"}}, self.catalog)

    def test_spec_hash_is_deterministic(self):
        a = validate_spec({"mode": "diocesan", "diocese": "us-st-louis"}, self.catalog)
        b = validate_spec({"diocese": "us-st-louis", "mode": "diocesan", "country": "us"}, self.catalog)
        self.assertEqual(spec_hash(a), spec_hash(b))

    def test_splice_respects_tit_ii_precedence(self):
        # 02-05: St. Agatha (universal Duplex = 3) vs St. Philip of Jesus (indult Duplex = 3)
        # Universal beats indult at equal rank & dignity -> St. Agatha stays first
        existing = "02-05=S. Agathae Virginis et Martyris=3="
        res = splice_feasts_into_day(
            existing,
            [
                {
                    "do_file": "02-05x-us-philip",
                    "latin": "S. Philippi a Jesu Martyris",
                    "rank_num": 3,
                    "dignity": "other",
                    "proprium": False,
                }
            ],
            infer_dignity,
        )
        self.assertTrue(res.startswith("02-05~02-05x-us-philip="))

        # Proper feast at equal rank beats universal -> proper goes first
        res_prop = splice_feasts_into_day(
            existing,
            [
                {
                    "do_file": "02-05x-local-saint",
                    "latin": "S. Localis Martyris",
                    "rank_num": 3,
                    "dignity": "other",
                    "proprium": True,
                }
            ],
            infer_dignity,
        )
        self.assertTrue(res_prop.startswith("02-05x-local-saint~02-05="))

        # Higher rank always wins
        res_hi = splice_feasts_into_day(
            existing,
            [
                {
                    "do_file": "02-05x-dedication",
                    "latin": "In Anniversario Dedicationis Ecclesiae",
                    "rank_num": 6,
                    "dignity": "lord",
                    "proprium": True,
                }
            ],
            infer_dignity,
        )
        self.assertTrue(res_hi.startswith("02-05x-dedication~02-05="))

    def test_isolated_workspace_creates_and_cleans_overlay(self):
        spec = validate_spec(
            {
                "mode": "diocesan",
                "base_calendar": "divino-afflatu-1962",
                "diocese": "us-st-louis",
                "order_attachment": "dominican-tertiary",
                "dedication": {"date": "12-15", "consecrated": True},
            },
            self.catalog,
        )
        feasts = collect_feasts(spec, self.catalog)
        self.assertTrue(any(f["id"] == "dedication" for f in feasts))
        self.assertTrue(any(f["id"] == "us-cabrini" for f in feasts))
        self.assertTrue(any(f["id"] == "op-dominic" for f in feasts))

        tmp = None
        with IsolatedWorkspace(spec, self.catalog, repo_root=REPO) as ws:
            tmp = ws.tmpdir
            self.assertTrue((tmp / "web" / "www" / "Tabulae" / "Kalendaria" / f"{ws.tag}.txt").exists())
            self.assertTrue((tmp / "web" / "www" / "horas" / "Latin" / "Sancti" / "12-15x-dedication.txt").exists())
            self.assertTrue((tmp / "web" / "www" / "horas" / "English" / "Sancti" / "12-15x-dedication.txt").exists())
            self.assertIn(ws.custom_version, (tmp / "web" / "www" / "Tabulae" / "data.txt").read_text())
            self.assertIn(ws.custom_version, (tmp / "web" / "www" / "horas" / "horas.dialog").read_text())
        self.assertFalse(tmp.exists())


if __name__ == "__main__":
    unittest.main()
