import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_ordo as O  # noqa: E402


SAMPLE_LAUDS = """
<P ALIGN="CENTER"><FONT COLOR="maroon">In Anniversario Dedicationis Ecclesiae ~ Duplex I classis</FONT></P>
<TABLE>
<TR><TD VALIGN='TOP' WIDTH='50%'><FONT COLOR="red"><I>Commemoratio Octavae Immaculatae Conceptionis</I></FONT></TD>
<TD VALIGN='TOP' WIDTH='50%'><FONT COLOR="red"><I>Commemoration of the Octave of the Immaculate Conception</I></FONT></TD></TR>
<TR><TD VALIGN='TOP' WIDTH='50%'><B><I>Preces Feriales</I></B></FONT> <FONT>{omittitur}</FONT></TD>
<TD VALIGN='TOP' WIDTH='50%'></TD></TR>
<TR><TD VALIGN='TOP' WIDTH='50%'><B><I>Suffragium</I></B></FONT> <FONT>{omittitur}</FONT></TD>
<TD VALIGN='TOP' WIDTH='50%'></TD></TR>
</TABLE>
"""

SAMPLE_MATINS = """
<P>Lectio 1</P><P>Lectio 9</P><P>Te Deum laudámus</P>
"""

SAMPLE_MASS = """
<P ALIGN="CENTER"><FONT COLOR="maroon">In Anniversario Dedicationis Ecclesiae ~ Duplex I classis</FONT></P>
<TABLE>
<TR><TD VALIGN='TOP' WIDTH='50%'><FONT COLOR="red"><I>Gloria</I></FONT> Gloria in excelsis Deo</TD>
<TD VALIGN='TOP' WIDTH='50%'><FONT COLOR="red"><I>Gloria</I></FONT> Glory to God</TD></TR>
<TR><TD VALIGN='TOP' WIDTH='50%'><FONT COLOR="red"><I>Oratio</I></FONT> Deus, qui nobis <FONT COLOR="red"><I>Commemoratio Octavae</I></FONT></TD>
<TD VALIGN='TOP' WIDTH='50%'><FONT COLOR="red"><I>Collect</I></FONT> O God <FONT COLOR="red"><I>Commemoration of the Octave</I></FONT></TD></TR>
<TR><TD VALIGN='TOP' WIDTH='50%'><FONT COLOR="red"><I>Credo</I></FONT> Credo in unum Deum</TD>
<TD VALIGN='TOP' WIDTH='50%'><FONT COLOR="red"><I>Credo</I></FONT> I believe</TD></TR>
<TR><TD VALIGN='TOP' WIDTH='50%'><FONT COLOR="red"><I>Præfatio</I></FONT> Dignum et justum est. <FONT COLOR="red"><I>de Dedicatione</I></FONT></TD>
<TD VALIGN='TOP' WIDTH='50%'></TD></TR>
<TR><TD VALIGN='TOP' WIDTH='50%'>Benedícat vos omnípotens Deus</TD><TD VALIGN='TOP' WIDTH='50%'></TD></TR>
<TR><TD VALIGN='TOP' WIDTH='50%'>Sequéntia sancti Evangélii <FONT COLOR="red"><I>Commemoratio Fer. IV</I></FONT> <FONT COLOR="red"><I>Luc. 1:26-38</I></FONT></TD>
<TD VALIGN='TOP' WIDTH='50%'></TD></TR>
</TABLE>
"""


class TestBuildOrdo(unittest.TestCase):
    def test_liturgical_color_and_exceptions(self):
        self.assertEqual(O.liturgical_color("Dominica III Adventus"), "rose")
        self.assertEqual(O.liturgical_color("Dominica IV in Quadragesima"), "rose")
        self.assertEqual(O.liturgical_color("S. Joannis ante Portam Latinam"), "red")
        self.assertEqual(O.liturgical_color("Ss. Innocentium Martyrum", weekday=2), "violet")
        self.assertEqual(O.liturgical_color("Ss. Innocentium Martyrum", weekday=6), "red")
        self.assertEqual(O.liturgical_color("In Anniversario Dedicationis Ecclesiae"), "white")
        self.assertEqual(O.liturgical_color("Dominica V post Pentecosten"), "green")
        self.assertEqual(O.liturgical_color("In Commemoratione Omnium Fidelium Defunctorum"), "black")

    def test_short_rank(self):
        self.assertEqual(O.short_rank("Double of the I Class"), "I cl.")
        self.assertEqual(O.short_rank("Double of the II Class"), "II cl.")
        self.assertEqual(O.short_rank("Greater Double"), "Gr. dup.")
        self.assertEqual(O.short_rank("Semidouble"), "Semidup.")
        self.assertEqual(O.short_rank("Double"), "Dup.")
        self.assertEqual(O.short_rank("Simple"), "Simp.")
        self.assertEqual(O.short_rank("Feria"), "Feria")

    def test_build_day_record(self):
        eng = {
            "date": "12-15-2027",
            "winner": "Commune/C8.txt",
            "headline": "In Anniversario Dedicationis Ecclesiae ~ Duplex I classis",
            "rank_field": "In Anniversario Dedicationis Ecclesiae;;Duplex I classis;;6",
            "vespera_line": "Vespera de sequenti; com. praeced.",
            "vespera_winner": "",
        }
        pages = {
            "Laudes": SAMPLE_LAUDS,
            "Matutinum": SAMPLE_MATINS,
            "Prima": "<P>Symbolum Athanasium</P>",
            "Vespera": "<TABLE></TABLE>",
            "Missa": SAMPLE_MASS,
        }
        rec = O.build_day_record(
            "2027-12-15",
            2,
            eng,
            pages,
            "en",
            "English",
            marks=["L1", "I"],
            calendar_slug="1954",
        )
        self.assertEqual(rec["date"], "2027-12-15")
        self.assertTrue(rec["major"])
        self.assertEqual(rec["color"], "white")
        self.assertEqual(rec["color_latin"], "alb.")
        self.assertEqual(rec["color_local"], "white")
        self.assertEqual(rec["rank"], "double of the I class")
        self.assertEqual(rec["rank_latin"], "dupl. I cl.")
        self.assertEqual(rec["rank_short"], "I cl.")
        self.assertEqual(rec["marks"], ["I", "L1"])
        self.assertEqual(rec["matins"], {"lessons": 9, "te_deum": True})
        self.assertEqual(rec["prime"]["quicumque"], True)
        self.assertEqual(rec["lauds"], {"preces": False, "suffragium": False})
        self.assertEqual(len(rec["commemorations"]), 1)
        self.assertEqual(rec["mass"]["gloria"], True)
        self.assertEqual(rec["mass"]["credo"], True)
        self.assertEqual(rec["mass"]["preface_la"], "Ded.")
        self.assertEqual(rec["mass"]["preface"], "of a Dedication")
        self.assertEqual(rec["mass"]["last_gospel"], "Fer. IV (Luc. 1:26-38)")
        self.assertEqual(rec["vespers"]["division_latin"], "Vesp. de seq., com. praec.")
        self.assertEqual(rec["vespers"]["division_local"], "Vespers of the following, commemoration of the day")
        self.assertIn("lect. I Noct. propr.", rec["ordo"]["latin"])
        self.assertIn("Init. lib.", rec["ordo"]["latin"])
        self.assertIn("Praef. Ded.", rec["ordo"]["latin"])
        self.assertIn("1st-nocturn lessons proper", rec["ordo"]["english"])
        self.assertIn("Preface of a Dedication", rec["ordo"]["english"])

    def test_gaudete_rose_and_cum_sanctissima(self):
        eng_gaudete = {
            "date": "12-12-2027",
            "winner": "Tempora/Adv3-0.txt",
            "headline": "Dominica III Adventus ~ Semiduplex Dominica I classis",
            "rank_field": "Dominica III Adventus;;Semiduplex Dominica I classis;;6",
            "vespera_line": "Vespera de Officio occurente",
            "vespera_winner": "",
        }
        pages = {
            "Laudes": '<P ALIGN="CENTER"><FONT COLOR="maroon">Dominica III Adventus ~ Semiduplex Dominica I classis</FONT></P>',
            "Matutinum": "<P>Lectio 9</P>",
            "Prima": "",
            "Vespera": "<TABLE></TABLE>",
            "Missa": '<P ALIGN="CENTER"><FONT COLOR="maroon">Dominica III Adventus ~ Semiduplex Dominica I classis</FONT></P>',
        }
        rec = O.build_day_record("2027-12-12", 6, eng_gaudete, pages, "en", "English", calendar_slug="divino-afflatu-1962")
        self.assertTrue(rec["major"])
        self.assertEqual(rec["office"]["local"], "3rd Sunday of Advent")
        self.assertEqual(rec["color"], "rose")
        self.assertEqual(rec["color_latin"], "ros. vel viol.")
        self.assertEqual(rec["color_local"], "rose or violet")
        self.assertIn("sine Te Deum", rec["ordo"]["latin"])
        self.assertIn("No Te Deum", rec["ordo"]["english"])

        # Cum sanctissima ad lib. saint on a regular weekday (e.g. Jan 31 St John Bosco or a post-1960 saint in policy)
        policy = O.load_cum_sanctissima()
        if policy.get("saints"):
            s = policy["saints"][0]
            mm, dd = s["date"].split("-")
            eng_fer = {
                "date": f"{mm}-{dd}-2027",
                "winner": "Tempora/Epi2-2.txt",
                "headline": "Feria Tertia infra Hebdomadam II post Epiphaniam ~ Feria",
                "rank_field": "Feria;;Feria;;1",
                "vespera_line": "Vespera de Officio occurente",
                "vespera_winner": "",
            }
            p_fer = {
                "Laudes": '<P ALIGN="CENTER"><FONT COLOR="maroon">Feria Tertia infra Hebdomadam II post Epiphaniam ~ Feria</FONT></P>',
                "Matutinum": "<P>Lectio 3</P>",
                "Prima": "",
                "Vespera": "<TABLE></TABLE>",
                "Missa": "",
            }
            rec_cs = O.build_day_record(f"2027-{mm}-{dd}", 1, eng_fer, p_fer, "en", "English", calendar_slug="divino-afflatu-1962")
            self.assertIsNotNone(rec_cs["ad_lib"])
            self.assertEqual(rec_cs["ad_lib"]["kind"], "office")
            self.assertTrue(rec_cs["ordo"]["latin"].startswith("Ad lib. "))
            self.assertTrue(rec_cs["ordo"]["english"].startswith("At choice, "))
            # Not applied on 1954
            rec_54 = O.build_day_record(f"2027-{mm}-{dd}", 1, eng_fer, p_fer, "en", "English", calendar_slug="1954")
            self.assertIsNone(rec_54["ad_lib"])

    def test_parse_kalendar_marks(self):
        html_doc = "<table><tr><td>17</td><td>Feria *L1* *I*</td></tr><tr><td>18</td><td>Feast *L1 ex Commune*</td></tr></table>"
        marks = O.parse_kalendar_marks({12: html_doc})
        self.assertEqual(marks["12-17"], ["I", "L1"])
        self.assertEqual(marks["12-18"], ["L1 ex Commune"])

    def test_merge_manifest(self):
        m1 = O.merge_manifest(None, [("1954", "en", 2026)], "abc123")
        m2 = O.merge_manifest(m1, [("1954", "en", 2027), ("monastic-1930", "en", 2027)], "def456")
        self.assertEqual(m2["rules_version"], "def456")
        self.assertEqual(m2["calendars"]["1954"]["languages"]["en"], [2026, 2027])
        self.assertEqual(m2["calendars"]["monastic-1930"]["languages"]["en"], [2027])


if __name__ == "__main__":
    unittest.main()
