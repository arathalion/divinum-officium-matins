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
        rec = O.build_day_record("2027-12-15", 2, eng, pages, "en", "English")
        self.assertEqual(rec["date"], "2027-12-15")
        self.assertEqual(rec["color"], "white")
        self.assertEqual(rec["rank_short"], "I cl.")
        self.assertEqual(rec["matins"], {"lessons": 9, "te_deum": True})
        self.assertEqual(rec["prime"]["quicumque"], True)
        self.assertEqual(rec["lauds"], {"preces": False, "suffragium": False})
        self.assertEqual(len(rec["commemorations"]), 1)
        self.assertEqual(rec["mass"]["gloria"], True)
        self.assertEqual(rec["mass"]["credo"], True)
        self.assertEqual(rec["mass"]["preface"], "de Dedicatione")
        self.assertEqual(rec["mass"]["last_gospel"], "Fer. IV Luc. 1:26-38")

    def test_merge_manifest(self):
        m1 = O.merge_manifest(None, [("1954", "en", 2026)], "abc123")
        m2 = O.merge_manifest(m1, [("1954", "en", 2027), ("monastic-1930", "en", 2027)], "def456")
        self.assertEqual(m2["rules_version"], "def456")
        self.assertEqual(m2["calendars"]["1954"]["languages"]["en"], [2026, 2027])
        self.assertEqual(m2["calendars"]["monastic-1930"]["languages"]["en"], [2027])


if __name__ == "__main__":
    unittest.main()
