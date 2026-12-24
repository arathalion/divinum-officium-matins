#!/usr/bin/env python3
"""Tests for spoken date, number, reference, and regnal formatting in script.py."""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script as S  # noqa: E402


class TestNumberHelpers(unittest.TestCase):
    def test_words(self):
        self.assertEqual(S.words(0), "zero")
        self.assertEqual(S.words(19), "nineteen")
        self.assertEqual(S.words(42), "forty-two")
        self.assertEqual(S.words(100), "one hundred")
        self.assertEqual(S.words(384), "three hundred and eighty-four")
        self.assertEqual(S.words(1000), "one thousand")
        self.assertEqual(S.words(1006), "one thousand and six")
        self.assertEqual(S.words(1510), "one thousand five hundred and ten")
        self.assertEqual(S.words(2006), "two thousand and six")
        self.assertEqual(S.words(2950), "two thousand nine hundred and fifty")
        self.assertEqual(S.words(5199), "five thousand one hundred and ninety-nine")

    def test_ordinals(self):
        self.assertEqual(S.ordinal_words(1), "first")
        self.assertEqual(S.ordinal_words(2), "second")
        self.assertEqual(S.ordinal_words(3), "third")
        self.assertEqual(S.ordinal_words(4), "fourth")
        self.assertEqual(S.ordinal_words(13), "thirteenth")
        self.assertEqual(S.ordinal_words(20), "twentieth")
        self.assertEqual(S.ordinal_words(21), "twenty-first")
        self.assertEqual(S.ordinal_words(47), "forty-seventh")
        self.assertEqual(S.ordinal_words(100), "one hundredth")
        self.assertEqual(S.ordinal_words(107), "one hundred and seventh")
        self.assertEqual(S.ordinal_words(194), "one hundred and ninety-fourth")
        self.assertEqual(S.ordinal_words(752), "seven hundred and fifty-second")
        self.assertEqual(S.ordinal_words(1032), "one thousand and thirty-second")
        self.assertEqual(S.ordinal_words(1510), "one thousand five hundred and tenth")
        self.assertEqual(S.ordinal_words(2015), "two thousand and fifteenth")
        self.assertEqual(S.ordinal_words(2957), "two thousand nine hundred and fifty-seventh")
        self.assertEqual(S.ordinal_words(5199), "five thousand one hundred and ninety-ninth")
        self.assertEqual(S.ordinal(22), "Twenty-Second")

    def test_year_words(self):
        self.assertEqual(S.year_words(35), "thirty-five")
        self.assertEqual(S.year_words(97), "ninety-seven")
        self.assertEqual(S.year_words(303), "three hundred and three")
        self.assertEqual(S.year_words(384), "three hundred and eighty-four")
        self.assertEqual(S.year_words(500), "five hundred")
        self.assertEqual(S.year_words(633), "six hundred and thirty-three")
        self.assertEqual(S.year_words(1000), "one thousand")
        self.assertEqual(S.year_words(1002), "one thousand and two")
        self.assertEqual(S.year_words(1042), "ten forty-two")
        self.assertEqual(S.year_words(1102), "eleven hundred and two")
        self.assertEqual(S.year_words(1200), "twelve hundred")
        self.assertEqual(S.year_words(1506), "fifteen hundred and six")
        self.assertEqual(S.year_words(1591), "fifteen ninety-one")
        self.assertEqual(S.year_words(1602), "sixteen hundred and two")
        self.assertEqual(S.year_words(1900), "nineteen hundred")
        self.assertEqual(S.year_words(2000), "two thousand")
        self.assertEqual(S.year_words(2006), "two thousand and six")
        self.assertEqual(S.year_words(2026), "twenty twenty-six")
        self.assertEqual(S.year_words(2950), "two thousand nine hundred and fifty")


class TestReportedExamples(unittest.TestCase):
    def test_2026_12_12_examples(self):
        self.assertEqual(
            S.clean("December 13th 2026, the 4th day of the Moon, were born into the better life:"),
            "The thirteenth day of December. The fourth day of the moon.",
        )
        self.assertEqual(S.clean("in the year 384"), "in the year three hundred and eighty-four")
        self.assertEqual(S.clean("about the year 293"), "about the year two hundred and ninety-three")
        self.assertEqual(S.clean("in the year 342"), "in the year three hundred and forty-two")
        self.assertEqual(S.clean("held in 325"), "held in three hundred and twenty-five")
        self.assertEqual(S.clean("died after the year 347"), "died after the year three hundred and forty-seven")
        self.assertEqual(S.clean("died in 1591"), "died in fifteen ninety-one")
        self.assertEqual(S.clean("1572-1641"), "fifteen seventy-two to sixteen forty-one")
        self.assertEqual(
            S.clean("He was consecrated on March 21, 633, and died in the year 669."),
            "He was consecrated on the twenty-first of March, six hundred and thirty-three, "
            "and died in the year six hundred and sixty-nine.",
        )
        self.assertEqual(S.clean("upon the 21st day of August"), "upon the twenty-first day of August")
        self.assertEqual(S.clean("upon the 10th day of December"), "upon the tenth day of December")
        self.assertEqual(S.clean("the 24th day of November"), "the twenty-fourth day of November")


class TestMartyrologyHeadings(unittest.TestCase):
    def test_heading_variants(self):
        self.assertEqual(
            S.clean("October 27th 2026, the 16th day of the Moon"),
            "The twenty-seventh day of October. The sixteenth day of the moon.",
        )
        self.assertEqual(
            S.clean("December 26th 2026, the 17th day of the Moon, was born into the higher life"),
            "The twenty-sixth day of December. The seventeenth day of the moon.",
        )
        self.assertEqual(
            S.clean("November 5th 2026, the 25th day of the Moon, are commemorated the holy Zacharias"),
            "The fifth day of November. The twenty-fifth day of the moon. "
            "On this day are commemorated the holy Zakka-ryus",
        )
        self.assertEqual(
            S.clean(
                "November 18th 2026, the 8th day of the Moon, is kept the feast of the Dedication. "
                "Consecrated by Urban VIII upon the 18th day of November (in the year 1626.)"
            ),
            "The eighteenth day of November. The eighth day of the moon. "
            "On this day is kept the feast of the Dedication. "
            "Consecrated by Urban the Eighth upon the eighteenth day of November in the year sixteen twenty-six.",
        )


class TestDatesRangesAndCounts(unittest.TestCase):
    def test_dates_and_abbreviated_months(self):
        self.assertEqual(
            S.clean("he became Pope on Jan. 3, 275, and died on Dec. 8, 283."),
            "he became Pope on the third of January, two hundred and seventy-five, "
            "and died on the eighth of December, two hundred and eighty-three.",
        )
        self.assertEqual(
            S.clean("(On Oct. 24) he was taken ill."),
            "On the twenty-fourth of October he was taken ill.",
        )
        self.assertEqual(
            S.clean("This happened on November 12th, 1632, when he was forty-three."),
            "This happened on the twelfth of November, sixteen thirty-two, when he was forty-three.",
        )
        self.assertEqual(
            S.clean("whose feast is kept on January 19."),
            "whose feast is kept on the nineteenth of January.",
        )
        self.assertEqual(
            S.clean("on the 27th of January, (438,) laid it"),
            "on the twenty-seventh of January, four hundred and thirty-eight, laid it",
        )

    def test_ranges_and_eras(self):
        self.assertEqual(
            S.clean("(a.d. 759-826.)"),
            "A.D. seven hundred and fifty-nine to eight hundred and twenty-six.",
        )
        self.assertEqual(
            S.clean("He succeeded Felix I (269-274);"),
            "He succeeded Felix the First two hundred and sixty-nine to two hundred and seventy-four;",
        )
        self.assertEqual(
            S.clean("Bishop of that see from 380-404, when he died."),
            "Bishop of that see from three hundred and eighty to four hundred and four, when he died.",
        )
        self.assertEqual(
            S.clean("the holy Prophet Malachi, (415 B.C.)"),
            "the holy Prophet Malachi, four hundred and fifteen B.C.",
        )

    def test_large_ordinals_and_kalenda(self):
        self.assertEqual(
            S.clean(
                "In the year 5199th from the creation, in the year 2957th from the flood, "
                "in the year 2015th from Abraham, in the year 1510th from Egypt, "
                "in the year 1032th from David, in the 194th Olympiad, in the 752nd from Rome."
            ),
            "In the year five thousand one hundred and ninety-ninth from the creation, "
            "in the year two thousand nine hundred and fifty-seventh from the flood, "
            "in the year two thousand and fifteenth from Abraham, "
            "in the year one thousand five hundred and tenth from Egypt, "
            "in the year one thousand and thirty-second from David, "
            "in the one hundred and ninety-fourth Olympiad, "
            "in the seven hundred and fifty-second from Rome.",
        )
        self.assertEqual(
            S.clean("Upon the same 15 th day of September"),
            "Upon the same fifteenth day of September",
        )

    def test_ages_counts_and_section_numbers(self):
        self.assertEqual(S.clean("being then 67 years of age."), "being then sixty-seven years of age.")
        self.assertEqual(
            S.clean("reigned three years, 7 months, and 62 days."),
            "reigned three years, seven months, and sixty-two days.",
        )
        self.assertEqual(S.clean("with 200 men and 70 women."), "with two hundred men and seventy women.")
        self.assertEqual(S.clean("1500 men followed him."), "one thousand five hundred men followed him.")
        self.assertEqual(S.clean("Letter 34"), "Letter thirty-four")
        self.assertEqual(S.clean("14. Let Us explain briefly."), "Let Us explain briefly.")


class TestReferencesDropped(unittest.TestCase):
    def test_references_are_not_spoken(self):
        self.assertEqual(S.clean("He said He shall go before Him in the spirit and power of Elias, (Luke i. 17.)"),
                         "He said He shall go before Him in the spirit and power of Elias.")
        self.assertEqual(S.clean("Matth. xvii. 10-12."), ".")
        self.assertEqual(S.clean("“I am the Way.” (John XIV, 6.)"), "“I am the Way.”")
        self.assertEqual(S.clean("Colossians, (iv, 14): Luke the physician"), "Colossians, Luke the physician")
        self.assertEqual(S.clean("Acts of the Apostles. (v, 40; xvi, 23.) They went"), "Acts of the Apostles. They went")
        self.assertEqual(S.clean("of whom we read, in Chron. xxiv. 22, that he"), "of whom we read, in Chronicles, that he")
        self.assertEqual(S.clean("shall be shut (xliv. 2.)"), "shall be shut.")
        self.assertEqual(S.clean("Pope John I, 526"), "Pope John the First, five hundred and twenty-six")

    def test_abbreviated_saint(self):
        self.assertEqual(S.clean("Commemoration of: S. Menna, Martyr"), "Commemoration of Saint Menna, Martyr")
        self.assertEqual(S.clean("SS. Tryphon and Respicius"), "Saints Tryphon and Respicius")

    def test_reference_only_line_is_not_a_segment(self):
        doc = {"date": "2026-12-13", "title": {"local": "Test"}, "lessons": [
            {"number": 1, "translation": {"parts": [{"paragraphs": ["Matth. xvii. 10-12.", "At that time."]}]}}]}
        spoken = [x for x, _ in S.script(doc)]
        self.assertNotIn(".", spoken)
        self.assertIn("At that time.", spoken)


class TestReferencesAndRegnal(unittest.TestCase):
    def setUp(self):
        S.SPEAK_REFERENCES = True

    def tearDown(self):
        S.SPEAK_REFERENCES = False

    def test_existing_and_extended_scripture_references(self):
        self.assertEqual(S.clean("(John i. 2)"), "John one, two")
        self.assertEqual(S.clean("(Matth. xiii. 41)"), "Matthew thirteen, forty-one")
        self.assertEqual(S.clean("See Luke xii. and following."), "See Luke twelve and following.")
        self.assertEqual(S.clean("(xviii. 35.)"), "chapter eighteen, thirty-five.")
        self.assertEqual(S.clean("Bk. ii."), "Book two.")
        self.assertEqual(S.clean("(2 Cor. viii, 18)"), "Second Corinthians eight, eighteen")
        self.assertEqual(S.clean("(Rom. ii, 16; Tim. ii, 8,)"), "Romans two, sixteen; Timothy two, eight,")
        self.assertEqual(S.clean("Colossians, (iv, 14):"), "Colossians, chapter four, fourteen:")
        self.assertEqual(S.clean("(1 Cor. 1:27)"), "First Corinthians one, twenty-seven")
        self.assertEqual(S.clean("(3:18.)"), "chapter three, eighteen.")
        self.assertEqual(S.clean("(Luke 6:30.)"), "Luke six, thirty.")
        self.assertEqual(S.clean("(Matthew 2:11)"), "Matthew two, eleven")
        self.assertEqual(S.clean("(Tit 2:7)"), "Titus two, seven")
        self.assertEqual(S.clean("(John xx. 30; xxi. 25.)"), "John twenty, thirty; chapter twenty-one, twenty-five.")
        self.assertEqual(
            S.clean("(Gen. ii. 9; iii. 22. John vi. 52.)"),
            "Genesis two, nine; chapter three, twenty-two. John six, fifty-two.",
        )
        self.assertEqual(
            S.clean("Acts of the Apostles. (v, 40; xvi, 23.)"),
            "Acts of the Apostles. chapter five, forty; chapter sixteen, twenty-three.",
        )
        self.assertEqual(
            S.clean("(Ex. xvi.33; Heb. ix. 4; John vi. 49-51.)"),
            "Exodus sixteen, thirty-three; Hebrews nine, four; John six, forty-nine to fifty-one.",
        )
        self.assertEqual(S.clean("in Chron. xxiv. 22,"), "in Chronicles twenty-four, twenty-two,")
        self.assertEqual(S.clean("(Jude 3,)"), "Jude three,")
        self.assertEqual(S.clean("“I am the Way.” (John XIV, 6.)"), "“I am the Way.” John fourteen, six.")
        # Inline parenthesized bare verse numbers are omitted smoothly.
        self.assertEqual(S.clean("members of Him (30) Who is"), "members of Him Who is")
        self.assertEqual(
            S.clean("To present Him to the Lord, (22.) In my Commentary"),
            "To present Him to the Lord. In my Commentary",
        )

    def test_regnal_numbers(self):
        self.assertEqual(S.clean("Pope Leo I."), "Pope Leo the First.")
        self.assertEqual(S.clean("Pope John I, 526"), "Pope John the First, five hundred and twenty-six")
        self.assertEqual(S.clean("Saint John I saw"), "Saint John I saw")
        self.assertEqual(S.clean("Gregory XV. among the Saints"), "Gregory the Fifteenth among the Saints")
        self.assertEqual(S.clean("confirmed by Pope Pius IX."), "confirmed by Pope Pius the Ninth.")
        self.assertEqual(S.clean("daughter to King Dagobert (II. She was Abbess"), "daughter to King Dagobert the Second. She was Abbess")
        self.assertEqual(S.clean("King Canute (IV.), whose feast"), "King Canute the Fourth, whose feast")
        self.assertEqual(S.clean("Pope Anastasius [I, in the year 401,]"), "Pope Anastasius the First, in the year four hundred and one,")
        self.assertEqual(S.clean("Richard II.) Duke of Normandy"), "Richard the Second Duke of Normandy")
        self.assertEqual(S.clean("King James I of Aragon"), "King James the First of Aragon")
        self.assertEqual(S.clean("holy Pope Silvester I who"), "holy Pope Silvester the First who")


class TestScriptIntegration(unittest.TestCase):
    def test_script_has_no_digits_and_is_idempotent(self):
        doc = {
            "date": "2026-12-12",
            "title": {"local": "Saturday within the Octave of the Immaculate Conception"},
            "lessons": [
                {
                    "number": 1,
                    "translation": {
                        "parts": [
                            {
                                "paragraphs": [
                                    "He died in 1591 after serving from 1572-1641 (John XIV, 6.).",
                                    "Consecrated on March 21, 633, in the year 669.",
                                ]
                            }
                        ]
                    },
                }
            ],
            "martyrology": {
                "translation": {
                    "heading": "December 13th 2026, the 4th day of the Moon, were born into the better life:",
                    "entries": [
                        "At Syracuse, she finished her testimony, in the year 303.",
                        "Clement XIV ordered her feast upon the 21st day of August.",
                    ],
                    "closing": "And elsewhere many other holy martyrs, confessors, and holy virgins.",
                }
            },
        }
        segs = S.script(doc)
        texts = [t for t, _ in segs]
        self.assertIn("The thirteenth day of December.", texts)
        self.assertIn("The fourth day of the moon.", texts)
        for t in texts:
            self.assertIsNone(re.search(r"\d", t), f"Digits remained in segment: {t!r}")
            self.assertEqual(S.clean(t), t, f"clean() was not idempotent on: {t!r}")

    def test_inline_rubrics_are_not_read(self):
        self.assertEqual(
            S.clean("nine months were passed after His conception, /:all kneel down:/ was born of the Virgin Mary"),
            "nine months were passed after His conception, was born of the Virgin Mary")
        self.assertEqual(S.clean("factus Homo. /:Hic autem in tono passionis::/ Nativitas"), "factus Homo. Nativitas")


if __name__ == "__main__":
    unittest.main(verbosity=2)
