"""Turn a daily-data JSON document into a spoken script: [(text, pause_after_seconds)]."""

import datetime
import json
import re
import sys

ORD = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
NOCTURN = {1: "First Nocturn", 4: "Second Nocturn", 7: "Third Nocturn"}
DAY_ORD = ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
           "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth",
           "eighteenth", "nineteenth", "twentieth", "twenty-first", "twenty-second", "twenty-third",
           "twenty-fourth", "twenty-fifth", "twenty-sixth", "twenty-seventh", "twenty-eighth",
           "twenty-ninth", "thirtieth", "thirty-first"]


# Douay-Rheims spellings respelled for the voice only (the text itself is unchanged).
PRONOUNCE = [
    (r"Machab", "Maccab"),            # Machabees, Machabeus: hard "k"
    (r"Ezechi", "Ezeki"),             # Ezechiel, Ezechias
    (r"Melchisedech", "Melchisedek"),
    (r"\bHenoch\b", "Henok"),
    # Hard "ch" in Hebrew and Greek names; the voice otherwise reads them as in "church".
    # Each respelling was checked against the voice's own phonemes.
    (r"\bZacharias\b", "Zakka-ryus"),
    (r"\bMalachias\b", "Mala-kyus"),
    (r"\bBarachias\b", "Bara-kyus"),
    (r"\bMicheas\b", "Mykeeas"),
    (r"\bAchaia\b", "Akaya"),
    (r"\bAchaz\b", "Akaz"),
    (r"\bAntiochus\b", "Antiocus"),
    (r"\bMisach\b", "Mysak"),
    (r"\bSidrach\b", "Sidrak"),
    (r"\bEutyches\b", "Eutikeez"),
    (r"\bJoachin\b", "Joakin"),
    (r"\bMelchom\b", "Melkom"),
    (r"\bBarach\b", "Barak"),
    (r"\bAlmachius\b", "Almakkius"),
    (r"\bAchillas\b", "Akillas"),
    (r"\bMechtilde\b", "Mektilde"),
    (r"\bBacchides\b", "Bakkideez"),
    (r"\bChanaan", "Kanaan"),
    (r"\bCham\b", "Kam"),
    (r"\b([Pp])asch", r"\1ask"),           # Pasch, Paschal
    (r"\b([Cc])atechumen", r"\1atakyumen"),
    (r"\bRavenna\b", "Revenna"),
    (r"\bTe Deum\b", "Tay Dayum"),       # Church Latin, not "tedium"        # stress on the second syllable, not "RAY-vuh-nuh"
    (r"Nabuchodonosor", "Nabukodonosor"),
    (r"æ", "ae"), (r"Æ", "Ae"), (r"œ", "oe"),
]


# Scripture references are printed "John i. 2" or "Matth. xiii. 41"; spoken as
# "John one, two" and "Matthew thirteen, forty-one" (no "chapter" or "verse").
_UNITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
          "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_ORD_UNITS = ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
              "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth",
              "eighteenth", "nineteenth"]
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
_FIRST = {"1": "First", "2": "Second", "3": "Third", "4": "Fourth"}
BOOKS = {
    "Matth": "Matthew", "Matt": "Matthew", "Matthew": "Matthew", "Marc": "Mark",
    "Apoc": "Revelation", "Rev": "Revelation",
    "Rom": "Romans", "Cor": "Corinthians", "Gal": "Galatians", "Eph": "Ephesians", "Phil": "Philippians",
    "Col": "Colossians", "Colossians": "Colossians", "Thess": "Thessalonians", "Tim": "Timothy", "Tit": "Titus",
    "Heb": "Hebrews", "Jas": "James", "Pet": "Peter", "Isa": "Isaiah", "Jer": "Jeremiah",
    "Ezech": "Ezekiel", "Ezek": "Ezekiel", "Dan": "Daniel", "Gen": "Genesis", "Exod": "Exodus", "Ex": "Exodus",
    "Lev": "Leviticus", "Num": "Numbers", "Deut": "Deuteronomy", "Judg": "Judges", "Prov": "Proverbs",
    "Eccles": "Ecclesiastes", "Eccl": "Ecclesiastes", "Ecclus": "Ecclesiasticus",
    "Cant": "Canticle of Canticles", "Wisd": "Wisdom", "Lam": "Lamentations", "Ps": "Psalm",
    "Zach": "Zechariah", "Soph": "Zephaniah", "Mich": "Micah", "Mal": "Malachi", "Hab": "Habakkuk",
    "Agg": "Aggeus", "Jon": "Jonas", "Neh": "Nehemiah", "Esth": "Esther", "Tob": "Tobias", "Bar": "Baruch",
    "Kings": "Kings", "Par": "Paralipomenon", "Paral": "Paralipomenon", "Chron": "Chronicles",
    "Esd": "Esdras", "Jos": "Josue", "Machab": "Machabees", "Mach": "Machabees",
    "John": "John", "Luke": "Luke", "Mark": "Mark", "Acts": "Acts", "Job": "Job", "Joel": "Joel", "Amos": "Amos",
    "Osee": "Osee", "Jude": "Jude", "Judith": "Judith", "Ruth": "Ruth", "Jonas": "Jonas", "Nahum": "Nahum",
    "Abdias": "Abdias", "Titus": "Titus", "Philemon": "Philemon",
}
_SINGLE_CHAPTER_BOOKS = ("Jude", "Philemon", "Abdias")
_NUMBERED_BOOKS = ("Corinthians", "Thessalonians", "Timothy", "Peter", "John", "Kings", "Machabees", "Chronicles")


def words(n):
    """Cardinal number in words (0..999999)."""
    if n < 0:
        return str(n)
    if n < 20:
        return _UNITS[n]
    if n < 100:
        return _TENS[n // 10] + ("-" + _UNITS[n % 10] if n % 10 else "")
    if n < 1000:
        return _UNITS[n // 100] + " hundred" + (" and " + words(n % 100) if n % 100 else "")
    if n < 1_000_000:
        th, rem = divmod(n, 1000)
        head = words(th) + " thousand"
        if rem == 0:
            return head
        return f"{head} {'and ' if rem < 100 else ''}{words(rem)}"
    return str(n)


def ordinal_words(n):
    """Lowercase ordinal in words: 21 -> 'twenty-first', 5199 -> 'five thousand one hundred and ninety-ninth'."""
    if n <= 0:
        return str(n)
    if n < 20:
        return _ORD_UNITS[n]
    if n < 100:
        tens, unit = divmod(n, 10)
        if unit == 0:
            return _TENS[tens][:-1] + "ieth"
        return _TENS[tens] + "-" + _ORD_UNITS[unit]
    if n < 1000:
        h, rem = divmod(n, 100)
        if rem == 0:
            return _UNITS[h] + " hundredth"
        return f"{_UNITS[h]} hundred and {ordinal_words(rem)}"
    if n < 1_000_000:
        th, rem = divmod(n, 1000)
        if rem == 0:
            return words(th) + " thousandth"
        return f"{words(th)} thousand {'and ' if rem < 100 else ''}{ordinal_words(rem)}"
    return str(n)


def ordinal(n):
    """Title-case ordinal in words: 22 is 'Twenty-Second'."""
    parts = ordinal_words(n).split(" ")
    return " ".join(p if p == "and" else "-".join(x.capitalize() for x in p.split("-")) for p in parts)


def year_words(n):
    """Spoken form of a calendar year: 384 -> 'three hundred and eighty-four',
    1591 -> 'fifteen ninety-one', 1900 -> 'nineteen hundred',
    2006 -> 'two thousand and six', 2026 -> 'twenty twenty-six'."""
    if n < 1000 or n >= 2100 or 1000 <= n <= 1009 or 2000 <= n <= 2009:
        return words(n)
    hi, lo = divmod(n, 100)
    if lo == 0:
        return f"{words(hi)} hundred"
    if lo < 10:
        return f"{words(hi)} hundred and {words(lo)}"
    return f"{words(hi)} {words(lo)}"


def roman(token):
    """Value of a Roman numeral, or None. A capital I misprinted for l ("Ixvi") reads as l."""
    t = token
    if len(t) > 1 and t[0] == "I" and t[1:2].islower():
        t = "l" + t[1:]
    t = t.lower()
    if not t or any(c not in _ROMAN for c in t):
        return None
    total = 0
    for a, b in zip(t, t[1:] + " "):
        v = _ROMAN[a]
        total += -v if _ROMAN.get(b, 0) > v else v
    return total


_BOOKS_PAT = "|".join(sorted(BOOKS, key=len, reverse=True))
_VERSES = r"\d+[a-c]?(?:\s?[-–]\s?\d+[a-c]?)?(?:,\s?\d+[a-c]?(?:\s?[-–]\s?\d+[a-c]?)?)*"
_CHAIN = r"(?:\s*;\s*(?:I?[ivxlc]+)[.,]\s?" + _VERSES + r")*"
# Roman-numeral chapter references: lowercase "John i. 2", "2 Cor. viii, 18", "John xx. 30; xxi. 25",
# or uppercase with explicit verses "John XIV, 6".
_REF = re.compile(
    r"\b(?:([1-4]) )?(" + _BOOKS_PAT + r")\.? "
    r"(?:(I?[ivxlc]+)\.(?:\s?(" + _VERSES + r")(" + _CHAIN + r"))?"
    r"|(I?[ivxlc]+|[IVXLC]+)[.,]\s?(" + _VERSES + r")(" + _CHAIN + r"))"
)
# Arabic chapter:verse references: "1 Cor. 1:27", "Luke 6:30", "Matthew 2:11", "Tit 2:7".
_REF_ARABIC = re.compile(r"\b(?:([1-4]) )?(" + _BOOKS_PAT + r")\.? (\d+):(" + _VERSES + r")")
# Single-chapter book with Arabic verse: "(Jude 3,)".
_REF_SINGLE = re.compile(r"\b(" + "|".join(_SINGLE_CHAPTER_BOOKS) + r") (\d+)\b")
_TITLES_BEFORE = re.compile(r"\b(?:Pope|King|Emperor|Saint|St\.|Blessed)\s+$")


def _verses(v):
    v = re.sub(r"(\d+)[a-c]\b", r"\1", v)
    return re.sub(r"\d+", lambda m: words(int(m.group(0))), re.sub(r"\s?[-–]\s?", " to ", v))


def _book_name(num, book):
    name = BOOKS[book]
    if num == "4" and name not in ("Kings", "Machabees"):
        num = None  # a stray footnote number, not part of the book's name
    if num:
        return f"{_FIRST[num]} {name}" if name in _NUMBERED_BOOKS else f"{num} {name}"
    return name


def _format_chain(chain):
    if not chain:
        return ""
    parts = []
    for m in re.finditer(r"(I?[ivxlc]+)[.,]\s?(" + _VERSES + r")", chain):
        c = roman(m.group(1))
        if c is not None:
            parts.append(f"; chapter {words(c)}, {_verses(m.group(2))}")
    return "".join(parts)


def _ref(m):
    num, book, c1, v1, ch1, c2, v2, ch2 = m.groups()
    chap = c1 or c2
    verses = v1 if c1 else v2
    chain = ch1 if c1 else ch2
    # Guard uppercase Roman chapter (e.g. "John XIV, 6") against matching regnal dates ("Pope John I, 526").
    if c2 and chap.isupper():
        if _TITLES_BEFORE.search(m.string[:m.start()]):
            return m.group(0)
        first_v = int(re.match(r"\d+", verses).group(0))
        if first_v > 176:
            return m.group(0)
    c = roman(chap)
    if c is None:
        return m.group(0)
    out = f"{_book_name(num, book)} {words(c)}"
    if verses:
        return f"{out}, {_verses(verses)}{_format_chain(chain)}"
    # A chapter alone keeps its full stop only where a sentence ends ("Luke xii. and ..." does not).
    rest = m.string[m.end():]
    return out + ("." if not rest.strip() or rest.lstrip()[:1] in ")]\u201d\"'" or rest.lstrip()[:1].isupper() else "")


def _ref_arabic(m):
    num, book, chap, verses = m.groups()
    return f"{_book_name(num, book)} {words(int(chap))}, {_verses(verses)}"


_BARE_REF = re.compile(r"\((I?[ivxlc]+)[.,]\s?(" + _VERSES + r")(" + _CHAIN + r")[.,]?\)")
_BARE_ARABIC = re.compile(r"\((\d+):(" + _VERSES + r")[.,]?\)")


# Matins does not read out chapter and verse; True speaks them ("John one, two") instead.
SPEAK_REFERENCES = False


def _mark(f):
    """Wrap a converted reference in markers so clean() can drop it from the spoken text."""
    def sub(m):
        r = f(m)
        if r == m.group(0):
            return r
        tail = "." if r.endswith(".") else ""
        return "\x01" + (r[:-1] if tail else r) + "\x02" + tail
    return sub


_MARKED = re.compile(r"\s*([(\[]\s*)?\x01[^\x02]*\x02(\s*[.,;:]?\s*[)\]])?")


_AFTER_PREP = re.compile(r"\b(in|from)\s+\x01([^\x02]*)\x02")
_BOOK_ONLY = re.compile(r"((?:(?:First|Second|Third|Fourth) )?(?!chapter\b)[A-Z][A-Za-z]*(?: of the [A-Z][a-z]+| of [A-Z][a-z]+)?)\b")


def drop_references(s):
    """Scripture references are not read aloud at Matins: remove them, with their brackets."""
    def sub(m):
        close = m.group(2) or ""
        if m.group(1):
            return re.sub(r"[\s)\]]", "", close)
        return close.strip()
    # "we read in Chron. xxiv. 22, that" keeps the book: "we read in Chronicles, that".
    s = _AFTER_PREP.sub(lambda m: f"{m.group(1)} {_BOOK_ONLY.match(m.group(2)).group(1)}"
                        if _BOOK_ONLY.match(m.group(2)) else m.group(0), s)
    s = _MARKED.sub(sub, s)
    s = re.sub(r"\s+([.,;:?!])", r"\1", s)
    s = re.sub(r"[,;:]+([.?!])", r"\1", s)
    s = re.sub(r"([,;:])[,;:]+", r"\1", s)
    s = re.sub(r"\(\s*\)|\[\s*\]", "", s)
    s = re.sub(r"([.?!][\u201d\u2019\"'])\.", r"\1", s)  # “I am the Way.” (John xiv. 6.)
    s = re.sub(r"(?<!\.)\.\.(?!\.)", ".", s)  # a stop left on each side of a dropped reference
    return s.strip()


def references(s):
    s = _REF.sub(_mark(_ref), s)
    s = _REF_ARABIC.sub(_mark(_ref_arabic), s)
    s = _REF_SINGLE.sub(_mark(lambda m: f"{m.group(1)} {words(int(m.group(2)))}"), s)
    # A reference to the book just named gives only chapter and verse: "(xviii. 35.)", "(iv, 14)", "(v, 40; xvi, 23.)".
    s = _BARE_REF.sub(_mark(
        lambda m: f"(chapter {words(roman(m.group(1)))}, {_verses(m.group(2))}{_format_chain(m.group(3))})"
                  + ("." if m.group(0).endswith(".)") else "")
        if roman(m.group(1)) else m.group(0)),
        s,
    )
    s = _BARE_ARABIC.sub(_mark(
        lambda m: f"(chapter {words(int(m.group(1)))}, {_verses(m.group(2))})"
                  + ("." if m.group(0).endswith(".)") else "")),
        s,
    )
    # Inline parenthesized verse numbers in homilies: "(30)", "(29)", "(32,)", ", (22.)".
    s = re.sub(r",?\s*\(\d{1,2}\.\)", ".", s)
    s = re.sub(r"\s*\(\d{1,2},?\)", "", s)
    return re.sub(r"\bBk\. ([ivxlc]+)\.", lambda m: f"Book {words(roman(m.group(1)) or 0)}.", s)


# "Leo I." is "Leo the First", but a bare "I" is usually the pronoun, so it is only
# read as a number after a name that popes and kings bear.
REGNAL_NAMES = ("Leo Nicholas Martin Gregory Pius Clement Innocent John Paul Sixtus Urban Benedict Boniface Stephen "
                "Felix Celestine Sylvester Silvester Alexander Adrian Anastasius Agatho Callistus Calixtus Eugene "
                "Hilary Julius Lucius Mark Victor Zosimus Symmachus Siricius Damasus Eusebius Hormisdas Vigilius "
                "Pelagius Sabinian Honorius Vitalian Sergius Constantine Gelasius Marcellus Marcellinus "
                "Cornelius Fabian Silverius Theodore Zachary Valentine Charles Henry Louis Edward Philip "
                "Ferdinand Francis Frederick William Peter Joseph Pontian Anicetus James Crispin").split()
_ROMAN_ONE = re.compile(r"\b((?:Pope|Saint|St\.|King|Emperor|Blessed) (?:" + "|".join(REGNAL_NAMES) + r")|(?:"
                        + "|".join(REGNAL_NAMES) + r")) [\(\[]?I\b(\.?)[\)\]]?(?=[,;:)\]]|\s*$|\s+[\(\[]?\d|\s+[A-Z]|\s+[a-z])")


def _one(m):
    # After Pope, King or Emperor the name is certainly numbered; otherwise only before punctuation or a year.
    # ("Saint John I saw" is the pronoun, so Saint and Blessed count only before punctuation.)
    titled = m.group(1).split(" ")[0] in ("Pope", "King", "Emperor")
    rest = m.string[m.end():]
    has_year = bool(re.match(r"\s+[\(\[]?\d{2,4}\b", rest))
    if not titled and not has_year and not (rest[:1] in ",;:)]" or not rest.strip() or m.group(2)):
        return m.group(0)
    end = "." if m.group(2) and (not rest.strip() or rest.lstrip()[:1].isupper()) else ""
    return m.group(1) + " the First" + end


_APPOSITIVE_TITLES = re.compile(
    r"^\s+(?:Duke|King|Queen|Pope|Emperor|Empress|Bishop|Archbishop|Cardinal|Count|Prince|Saint)\b"
)


def _regnal(m):
    n = roman(m.group(2))
    if not m.group(2) or n is None or n < 2:
        return m.group(0)
    rest = m.string[m.end():]
    keep_dot = (
        bool(m.group(3))
        and (not rest.strip() or (rest.lstrip()[:1].isupper() and not _APPOSITIVE_TITLES.match(rest)))
    )
    return f"{m.group(1)} the {ordinal(n)}{'.' if keep_dot else ''}"


_MONTHS_FULL = ("January", "February", "March", "April", "May", "June",
                "July", "August", "September", "October", "November", "December")
_MONTH_ABBR = {"Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April",
               "Aug": "August", "Sept": "September", "Sep": "September",
               "Oct": "October", "Nov": "November", "Dec": "December"}
_MONTH_PAT = "|".join(_MONTHS_FULL) + r"|(?:Jan|Feb|Mar|Apr|Aug|Sept?|Oct|Nov|Dec)\."

_MART_HEAD = re.compile(
    r"^(" + "|".join(_MONTHS_FULL) + r")\s+(\d{1,2})(?:st|nd|rd|th)?\s+\d{4},\s+"
    r"the\s+(\d{1,2})(?:st|nd|rd|th)?\s+day\s+of\s+the\s+Moon(?:,?\s*(.*))?$"
)
_MART_BOILERPLATE = re.compile(r"^(?:were|was)\s+born\s+into\s+the\s+(?:better|higher)\s+life:?$", re.I)

_MONTH_DAY_YEAR = re.compile(r"\b(" + _MONTH_PAT + r")\s+(\d{1,2})(?:st|nd|rd|th)?,\s*(\d{2,4})\b")
_MONTH_DAY = re.compile(r"\b(" + _MONTH_PAT + r")\s+(\d{1,2})(?:st|nd|rd|th)?\b(?!\s*[-–—]\s*\d)")
_YEAR_RANGE = re.compile(r"\b(\d{2,4})\s*[-–—]\s*(\d{2,4})\b")
_ORDINAL_NUM = re.compile(r"\b(\d+)\s?(?:st|nd|rd|th)\b")
_COUNT_UNIT = re.compile(
    r"^\s+(?:years?|days?|months?|men|women|martyrs?|monks?|soldiers?|people|souls?|"
    r"cubits?|miles?|stadia|talents?|shekels?|others?|holy)\b",
    re.I,
)


def _expand_month(m_str):
    return _MONTH_ABBR.get(m_str.rstrip("."), m_str)


def martyrology_heading(s):
    """Read a Martyrology heading as the Martyrology announces a day, dropping the civil year."""
    m = _MART_HEAD.match(s.strip())
    if not m:
        return s
    month, day, moon, tail = m.group(1), int(m.group(2)), int(m.group(3)), (m.group(4) or "").strip()
    announce = f"The {ordinal_words(day)} day of {month}. The {ordinal_words(moon)} day of the moon."
    if not tail or _MART_BOILERPLATE.match(tail):
        return announce
    if re.match(r"^(?:is|are|was|were)\b", tail, re.I):
        return f"{announce} On this day {tail}"
    return f"{announce} {tail[0].upper() + tail[1:]}"


def _month_day_year(m):
    day = int(m.group(2))
    if not 1 <= day <= 31:
        return m.group(0)
    return f"the {ordinal_words(day)} of {_expand_month(m.group(1))}, {year_words(int(m.group(3)))}"


def _month_day(m):
    day = int(m.group(2))
    if not 1 <= day <= 31:
        return m.group(0)
    return f"the {ordinal_words(day)} of {_expand_month(m.group(1))}"


def _bare_number(m):
    raw = m.group(0).replace(",", "")
    n = int(raw)
    if "," not in m.group(0) and 1010 <= n <= 2099 and not _COUNT_UNIT.match(m.string[m.end():]):
        return year_words(n)
    return words(n)


def spoken_numbers(s):
    """Convert dates, year ranges, ordinals, years, and remaining numbers to spoken words."""
    # Drop leading encyclical/section numbers at the start of a paragraph (e.g. "14. Let Us explain...").
    s = re.sub(r"^\d+\.\s+(?=[A-Z])", "", s)
    # Normalize lowercase era abbreviations so TTS spells them as initials.
    s = re.sub(r"\ba\.d\.", "A.D.", s)
    s = re.sub(r"\bb\.c\.", "B.C.", s)
    s = _MONTH_DAY_YEAR.sub(_month_day_year, s)
    s = _MONTH_DAY.sub(_month_day, s)
    s = _YEAR_RANGE.sub(lambda m: f"{year_words(int(m.group(1)))} to {year_words(int(m.group(2)))}", s)
    s = _ORDINAL_NUM.sub(lambda m: ordinal_words(int(m.group(1))), s)
    s = re.sub(r"\b\d{1,3}(?:,\d{3})+\b|\b\d+\b", _bare_number, s)
    return s


def clean(s):
    s = re.sub(r"\s*/:.*?:/", "", s)  # a rubric inside the text ("/:all kneel down:/") is not read aloud
    s = martyrology_heading(s)
    s = references(s)
    s = s.replace("\x01", "").replace("\x02", "") if SPEAK_REFERENCES else drop_references(s)
    s = _ROMAN_ONE.sub(_one, s)
    for pat, rep in PRONOUNCE:
        s = re.sub(pat, rep, s)
    s = re.sub(r"\bSts\.", "Saints", s)
    s = re.sub(r"\bSS\. (?=[A-Z])", "Saints ", s)
    s = re.sub(r"\bS\. (?=[A-Z])", "Saint ", s)  # "Commemoration of: S. Menna"
    s = re.sub(r"\bCommemoration of:", "Commemoration of", s)
    s = re.sub(r"\bSt\.", "Saint", s)
    s = s.replace("(", "").replace(")", "").replace("[", "").replace("]", "")
    s = re.sub(r"\b([A-Z][a-z]+) (X{0,3}(?:IX|IV|V?I{0,3}))\b(\.?)", _regnal, s)
    s = spoken_numbers(s)
    s = s.replace("*", "").replace("†", "")
    s = re.sub(r"\bAnd so on\.", "And so on.", s)
    return re.sub(r"\s+", " ", s).strip()


# Pauses (seconds). Each sentence is read on its own so it can be followed by a
# breath; long sentences are split at a colon or semicolon with a shorter one.
SENTENCE = 0.6
CLAUSE = 0.3
HEADING = 1.0      # after a title
RESPONSORY = 2.0   # between a lesson and its responsory
PART = 1.2         # after a block of text inside a lesson
LESSON = 2.0       # after a lesson and its responsory
NOCTURN_GAP = 2.5  # before a new Nocturn


def sentences(text, limit=300):
    """[(piece, pause)] for a passage: one piece per sentence, long ones split at ; or :."""
    out = []
    for sent in re.split(r"(?<=[.?!])\s+(?=[A-Z\u201c\"'(])", text):
        if len(sent) <= limit:
            out.append([sent, SENTENCE])
            continue
        cur = ""
        for clause in re.split(r"(?<=[;:])\s+", sent):
            if cur and len(cur) + len(clause) > limit:
                out.append([cur, CLAUSE])
                cur = clause
            else:
                cur = f"{cur} {clause}".strip()
        if cur:
            out.append([cur, SENTENCE])
    return out


def script(doc):
    seg = []

    def say(text, pause=SENTENCE):
        seg.extend(x for x in sentences(clean(text)) if re.search(r"[A-Za-z]", x[0]))
        if seg:
            seg[-1][1] = pause

    def gap(pause):
        if seg:
            seg[-1][1] = max(seg[-1][1], pause)

    d = datetime.date.fromisoformat(doc["date"])
    say(f"Matins for {d.strftime('%A')}, the {DAY_ORD[d.day]} of {d.strftime('%B')}.", 0.8)
    say(doc["title"]["local"] + ".", PART)
    comms = doc.get("commemorations") or []
    if comms:
        say("With a commemoration of " + " and ".join(c["local"] for c in comms) + ".", PART)
    gap(LESSON)

    nine = len(doc["lessons"]) >= 8
    for les in doc["lessons"]:
        n = les["number"]
        if nine and n in NOCTURN:
            gap(NOCTURN_GAP)
            say(NOCTURN[n] + ".", HEADING)
        # Only the Nocturns are named; the lessons follow one another without announcement.
        t = les["translation"]
        for part in t["parts"]:
            if part.get("title"):
                say(clean(part["title"]).rstrip(".") + ".", HEADING)
            if part.get("verses"):
                say(" ".join(v["text"] for v in part["verses"]), PART)
            for p in part.get("paragraphs", []):
                say(p, PART)
        gap(PART)
        resp = t.get("responsory") or []
        if resp:
            gap(RESPONSORY)  # a pause, not an announcement, before the responsory
            for r in resp:
                if r["type"] == "respond":
                    say(" ".join(x for x in (r["text"], r.get("repeat", "")) if x), PART)
                else:
                    say(r["text"], PART)
        gap(LESSON)
        if t.get("te_deum"):
            say("Here follows the Te Deum.", LESSON)

    # The Martyrology read at Prime today, which announces tomorrow.
    m = (doc.get("martyrology") or {}).get("translation")
    if m and m.get("entries"):
        gap(LESSON)
        say("The Martyrology, for tomorrow.", HEADING)
        if m.get("heading"):
            say(m["heading"], PART)
        for entry in m["entries"]:
            say(entry, PART)
        if m.get("closing"):
            say(m["closing"], PART)

    say("Thanks be to God.", 1.0)
    return seg


if __name__ == "__main__":
    doc = json.load(open(sys.argv[1], encoding="utf-8"))
    segs = script(doc)
    json.dump(segs, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(len(segs), "segments,", sum(len(s) for s, _ in segs), "characters")
