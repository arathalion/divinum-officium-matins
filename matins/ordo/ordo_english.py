"""English for the Ordo: the titles DO's English files leave in Latin (the Proper of Time,
octave days, vigils, Ember days and the feasts of Our Lord and Our Lady), ranks, colours,
prefaces and the orations the rubrics add.

english_title(latin) returns None when it has no rule for a title, so the caller can
fall back to DO's English [Officium] or to the Latin, and list it for review.
"""
import re

ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10,
         "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15, "XVI": 16, "XVII": 17, "XVIII": 18,
         "XIX": 19, "XX": 20, "XXI": 21, "XXII": 22, "XXIII": 23, "XXIV": 24}
ORD_WORD = {"Prima": 1, "Secunda": 2, "Tertia": 3, "Quarta": 4, "Quinta": 5, "Sexta": 6, "Septima": 7}
DAY = {2: "Monday", 3: "Tuesday", 4: "Wednesday", 5: "Thursday", 6: "Friday"}


def ordinal(n):
    n = int(n)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def num(tok):
    tok = tok.strip(".")
    if tok in ROMAN:
        return ROMAN[tok]
    if tok.capitalize() in ORD_WORD:
        return ORD_WORD[tok.capitalize()]
    return None


# Feasts named in octaves and vigils, and the feasts of Our Lord and Our Lady
OCTAVE_OF = [
    (r"Epiphani", "the Epiphany"), (r"Pasch", "Easter"), (r"Pentecost", "Pentecost"),
    (r"Ascension", "the Ascension"), (r"Corporis Christi", "Corpus Christi"),
    (r"Cordis", "the Sacred Heart"), (r"Joseph", "the Solemnity of St Joseph"),
    (r"Assumption", "the Assumption"), (r"Nativitatis Beatæ|Nativitatis B", "the Nativity of Our Lady"),
    (r"Nativitatis S\. Joannis|Joannis Baptist", "St John the Baptist"),
    (r"Nativitatis|Natalis", "Christmas"),
    (r"Concept|Immaculatæ", "the Immaculate Conception"), (r"Laurentii", "St Lawrence"),
    (r"Petri et Pauli|Apostolorum Petri", "SS Peter and Paul"), (r"Omnium Sanctorum", "All Saints"),
    (r"Stephani", "St Stephen"), (r"Joannis Ap", "St John"), (r"Innocentium", "the Holy Innocents"),
    (r"Matthæi|Matthaei", "St Matthew"), (r"Andreæ|Andreae", "St Andrew"), (r"Thomæ|Thomae", "St Thomas"),
    (r"Jacobi", "St James"), (r"Bartholomæi|Bartholomaei", "St Bartholomew"),
    (r"Simonis", "SS Simon and Jude"), (r"Matthiæ|Matthiae", "St Matthias"),
]
FEASTS = [
    (r"^In Circumcisione Domini", "The Circumcision of Our Lord"),
    (r"^In Epiphania Domini", "The Epiphany of Our Lord"),
    (r"Sanctissimi Nominis Jesu", "The Most Holy Name of Jesus"),
    (r"Familiæ|Familiae", "The Holy Family"),
    (r"^In Purificatione", "The Purification of Our Lady"),
    (r"^In Apparitione Beatæ Mariæ", "The Apparition of Our Lady at Lourdes"),
    (r"^In Annuntiatione", "The Annunciation of Our Lady"),
    (r"^Septem Dolorum", "The Seven Sorrows of Our Lady"),
    (r"^Inventione Sanctæ Crucis|^In Inventione Sanctæ Crucis", "The Finding of the Holy Cross"),
    (r"^In Exaltatione Sanctæ Crucis", "The Exaltation of the Holy Cross"),
    (r"^Beatæ Mariæ Virginis Reginæ", "The Queenship of Our Lady"),
    (r"^In Visitatione", "The Visitation of Our Lady"),
    (r"Monte Carmelo", "Our Lady of Mount Carmel"),
    (r"ad Nives", "The Dedication of St Mary of the Snows"),
    (r"^In Transfiguratione", "The Transfiguration of Our Lord"),
    (r"^In Assumptione", "The Assumption of Our Lady"),
    (r"^Immaculati Cordis", "The Immaculate Heart of Mary"),
    (r"^In Nativitate Beatæ Mariæ|^Nativitate Beatæ Mariæ", "The Nativity of Our Lady"),
    (r"^Sanctæ Mariæ Sabbato", "Saturday Office of Our Lady"),
    (r"Sanctissimi Nominis Beatæ Mariæ|S\. Nominis Beatæ Mariæ", "The Holy Name of Mary"),
    (r"de Mercede", "Our Lady of Ransom"),
    (r"Rosarii", "The Most Holy Rosary"),
    (r"^Maternitatis", "The Motherhood of Our Lady"),
    (r"^In Præsentatione Beatæ Mariæ", "The Presentation of Our Lady"),
    (r"Domini Nostri Jesu Christi Regis", "Christ the King"),
    (r"^In Commemoratione Omnium Fidelium Defunctorum", "All Souls"),
    (r"^Omnium Sanctorum", "All Saints"),
    (r"(Archi)?[Bb]asilicæ Ss\. Salvatoris", "The Dedication of the Archbasilica of the Most Holy Saviour"),
    (r"Basilicarum Ss\. Apostolorum", "The Dedication of the Basilicas of SS Peter and Paul"),
    (r"^In Conceptione Immaculata", "The Immaculate Conception of Our Lady"),
    (r"^In Nativitate Domini", "Christmas Day"),
    (r"Pretiosissimi Sanguinis", "The Most Precious Blood of Our Lord"),
    (r"^Sacratissimi Cordis Jesu|^Sanctissimi Cordis", "The Most Sacred Heart of Jesus"),
    (r"^Festum Sanctissimi Corporis Christi|^Sanctissimi Corporis Christi", "Corpus Christi"),
    (r"^In Ascensione Domini", "The Ascension of Our Lord"),
    (r"Patrocinii St\. Joseph|Solemnitas S\. Joseph", "The Solemnity of St Joseph, Patron of the Universal Church"),
]
SEASON = [
    (r"(?i)post Epiphaniam", "after Epiphany"), (r"(?i)post Pentecosten", "after Pentecost"),
    (r"(?i)post Pascha", "after Easter"), (r"Adventus", "of Advent"), (r"in Quadragesima", "of Lent"),
]


def octave_of(s):
    for pat, en in OCTAVE_OF:
        if re.search(pat, s):
            return en
    return None


def english_title(la):
    s = re.sub(r"\s+[IVX]+\. (Januarii|Februarii|Martii|Aprilis|Maji|Junii|Julii|Augusti|Septembris|Octobris|"
               r"Novembris|Decembris)$", "", la.strip())
    for pat, en in FEASTS:
        if re.search(pat, s):
            return en
    simple = {
        "Dominica in Septuagesima": "Septuagesima Sunday", "Dominica in Sexagesima": "Sexagesima Sunday",
        "Dominica in Quinquagesima": "Quinquagesima Sunday", "Feria IV Cinerum": "Ash Wednesday",
        "Dominica de Passione": "Passion Sunday", "Dominica in Palmis": "Palm Sunday",
        "Feria Quinta in Cena Domini": "Maundy Thursday", "Feria Quinta in Cœna Domini": "Maundy Thursday",
        "Feria Sexta in Parasceve": "Good Friday", "Sabbato Sancto": "Holy Saturday",
        "Dominica Resurrectionis": "Easter Sunday", "Sabbato in Albis": "Low Saturday (Saturday in the Octave of Easter)",
        "Dominica in Albis in Octava Paschæ": "Low Sunday (the Octave Day of Easter)",
        "Dominica Pentecostes": "Whitsunday (Pentecost)", "Sabbato in Vigilia Pentecostes": "The Vigil of Pentecost",
        "Dominica Sanctissimæ Trinitatis": "Trinity Sunday",
        "Dominica infra Octavam Ascensionis": "Sunday within the Octave of the Ascension",
        "Dominica infra Octavam Nativitatis": "Sunday within the Octave of Christmas",
        "Dominica infra Octavam Epiphaniæ": "Sunday within the Octave of the Epiphany",
    }
    if s in simple:
        return simple[s]
    m = re.match(r"^(Feria|Sabbato) (\w+) post Cineres$", s) or re.match(r"^(Sabbato) post Cineres$", s)
    if m:
        day = "Saturday" if m.group(1) == "Sabbato" else DAY.get(num(m.group(2)) or 0)
        return f"{day} after Ash Wednesday" if day else None
    if re.match(r"^(Feria Secunda|Feria II) in Rogationibus", s):
        return "Rogation Monday"
    m = re.match(r"^(Feria (\w+)|Sabbato) Quat+uor [Tt]emporum ?(.*)$", s)
    if m:
        day = "Saturday" if m.group(1) == "Sabbato" else DAY.get(num(m.group(2)) or 0)
        tail = m.group(3)
        when = ("in Lent" if "Quadrages" in tail else "of Pentecost" if "Pentecost" in tail else
                "in September" if "Septembr" in tail else "in Advent" if "Advent" in tail else "")
        return f"Ember {day} {when}".strip() if day else None
    # Sundays
    m = re.match(r"^Dominica (\w+)(?: quæ superfuit)?(?: et [Uu]ltima)? ([Pp]ost Epiphaniam|[Pp]ost Pentecosten|Post Pascha|Adventus|in Quadragesima)(.*)$", s)
    if m and num(m.group(1)):
        n = num(m.group(1))
        season = next(en for pat, en in SEASON if re.search(pat, m.group(2)))
        out = f"{ordinal(n)} Sunday {season}"
        if "quæ superfuit" in s:
            out += " (resumed)"
        if "ltima" in s:
            out = f"{ordinal(n)} and last Sunday {season}"
        rest = m.group(3).strip(" ,")
        if rest.startswith("infra Octavam"):
            out += f", within the Octave of {octave_of(rest) or rest}"
        return out
    # Ferias of the seasons
    m = re.match(r"^(Feria (\w+)|Sabbato) infra Hebdomadam (\w+) (post Epiphaniam|post Octavam Paschæ|post Octavam Paschae|"
                 r"post Octavam Pentecostes|in Quadragesima|Adventus)", s, re.I)
    if m:
        day = "Saturday" if m.group(1) == "Sabbato" else DAY.get(num(m.group(2)) or 0)
        n = num(m.group(3))
        where = m.group(4).lower()
        if not day or not n:
            return None
        if "epiphan" in where:
            return f"{day} of the {ordinal(n)} week after Epiphany"
        if "pasch" in where:
            return f"{day} of the {ordinal(n)} week after the Octave of Easter"
        if "pentecost" in where:
            return f"{day} of the {ordinal(n)} week after the Octave of Pentecost"
        if "quadrages" in where:
            return f"{day} of the {ordinal(n)} week of Lent"
        return f"{day} of the {ordinal(n)} week of Advent"
    m = re.match(r"^(Feria (\w+)|Sabbato) infra Hebdomadam Passionis", s)
    if m:
        day = "Saturday" if m.group(1) == "Sabbato" else DAY.get(num(m.group(2)) or 0)
        return f"{day} in Passion Week" if day else None
    m = re.match(r"^Feria (\w+) Majoris Hebdomadæ", s)
    if m and DAY.get(num(m.group(1)) or 0):
        return f"{DAY[num(m.group(1))]} in Holy Week"
    m = re.match(r"^(Feria (\w+)|Sabbato) (infra|post) [Oo]ctavam (.*)$", s)
    if m:
        day = "Saturday" if m.group(1) == "Sabbato" else DAY.get(num(m.group(2)) or 0)
        of = octave_of(m.group(4))
        if day and of:
            return f"{day} {'within' if m.group(3) == 'infra' else 'after'} the Octave of {of}"
    # octave days
    m = re.match(r"(?i)^(?:De )?(?:Die )?(\w+)(?: die)? infra octavam (.*)$", s)
    if m and num(m.group(1)) and octave_of(m.group(2)):
        return f"{['', '', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth', 'Seventh'][num(m.group(1))]} day within the Octave of {octave_of(m.group(2))}"
    m = re.match(r"^(?:In|Die) Octava (.*)$", s)
    if m and octave_of(m.group(1)):
        return f"The Octave Day of {octave_of(m.group(1))}"
    m = re.match(r"^(?:Sabbato )?[Ii]n [Vv]igilia (.*)$", s)
    if m:
        of = octave_of(m.group(1)) or re.sub(r"^S\. ", "St ", m.group(1))
        return f"The Vigil of {of}"
    return None


RANK = [
    (r"^Duplex I\. classis", "dupl. I cl.", "double of the I class"),
    (r"^Duplex II\. classis", "dupl. II cl.", "double of the II class"),
    (r"^Duplex majus", "dupl. maj.", "greater double"),
    (r"^Duplex", "dupl.", "double"),
    (r"^Semiduplex Dominica I\. classis", "semid., Dom. I cl.", "semidouble, Sunday of the I class"),
    (r"^Semiduplex Dominica II\. classis", "semid., Dom. II cl.", "semidouble, Sunday of the II class"),
    (r"^Semiduplex Dominica anticipata", "semid., Dom. anticip.", "semidouble, Sunday anticipated"),
    (r"^Semiduplex Vigilia I\. classis", "semid., Vig. I cl.", "semidouble, vigil of the I class"),
    (r"^Semiduplex Vigilia II\. classis", "semid., Vig. II cl.", "semidouble, vigil of the II class"),
    (r"^Semiduplex", "semid.", "semidouble"),
    (r"^Simplex", "simpl.", "simple"),
    (r"^Feria major", "fer. maj.", "greater feria"),
    (r"^Feria privilegiata", "fer. priv.", "privileged feria"),
    (r"^Feria", "fer.", "feria"),
    (r"^Vigilia", "vig.", "vigil"),
]


def rank(r):
    for pat, la, en in RANK:
        if re.match(pat, r):
            extra_la = extra_en = ""
            m = re.search(r"(I{1,3})\. ordinis", r)
            if m:
                extra_la, extra_en = f" (oct. {m.group(1)} ord.)", f" (octave of the {m.group(1)} order)"
            return la + extra_la, en + extra_en
    return r, r


COLOUR = {"albus": ("alb.", "white"), "ruber": ("rub.", "red"), "viridis": ("vir.", "green"),
          "violaceus": ("viol.", "violet"), "niger": ("nig.", "black"), "rosaceus": ("ros. vel viol.", "rose or violet")}

PREFACE = {
    "Communis": ("Comm.", "Common"), "de Beata Maria Virgine": ("B.M.V.", "of Our Lady"),
    "de Quadragesima": ("Quadr.", "of Lent"), "Paschalis": ("Pasch.", "of Easter"),
    "de sanctissima Trinitate": ("Trin.", "of the Holy Trinity"), "de Nativitate Domini": ("Nat.", "of Christmas"),
    "de Adventu": ("Adv.", "of Advent"), "de Apostolis": ("App.", "of the Apostles"),
    "de Sancta Cruce": ("Cruc.", "of the Holy Cross"), "de Ascensione Domini": ("Asc.", "of the Ascension"),
    "de Epiphania Domini": ("Epiph.", "of the Epiphany"), "de S. Joseph": ("S. Jos.", "of St Joseph"),
    "de Spiritu Sancto": ("Spir. S.", "of the Holy Ghost"), "de sacratissimo Cordis Jesu": ("SS. Cord.", "of the Sacred Heart"),
    "in Dedicatione Ecclesiae": ("Ded.", "of a Dedication"), "de S. Joannis Baptistæ": ("S. Joan. Bapt.", "of St John the Baptist"),
    "de D.N. Jesu Christi Rege": ("Chr. Reg.", "of Christ the King"), "Defunctorum": ("Def.", "of the Dead"),
}

ORATION = [
    (r"^Ad poscenda suffragia Sanctorum", "A cunctis", "A cunctis (of the Saints)"),
    (r"^Contra persecutores Ecclesiæ \(vel ad libitum\)", "Eccl. vel ad lib.", "for the Church, or at choice"),
    (r"^Contra persecutores Ecclesiæ", "Eccl.", "for the Church"),
    (r"^de S\. Maria tempore Adventus", "de B.M.V. (Deus qui de b. Mariae)", "of Our Lady (Advent)"),
    (r"^de S\. Maria tempore post partum", "de B.M.V. (Deus qui salutis)", "of Our Lady (Christmastide)"),
    (r"^de S\. Maria \(vel ad libitum\)", "de B.M.V. vel ad lib.", "of Our Lady, or at choice"),
    (r"^de S\. Maria", "de B.M.V.", "of Our Lady"),
    (r"^Pro [Pp]apa \(vel ad libitum\)", "pro Papa vel ad lib.", "for the Pope, or at choice"),
    (r"^Pro [Pp]apa", "pro Papa", "for the Pope"),
    (r"^Pro vivis et mortuis", "pro vivis et def.", "for the living and the dead"),
    (r"^Ad Spiritum Sanctum", "de Spir. S.", "of the Holy Ghost"),
    (r"^Pro fidei propagatione", "pro Fidei propag.", "for the Propagation of the Faith"),
    (r"^Pro S\. Petro", "de S. Petro", "of St Peter"),
    (r"^In Anniversario Dedicationis Ecclesiæ", "Anniv. Ded.", "of the Anniversary of the Dedication"),
    (r"^Pro rogationibus", "de Rogat.", "of the Rogations"),
    (r"^Pro Feria", "de Fer.", "of the feria"),
]


def oration(h):
    """(latin, english, commemorated name or None) for an oration heading."""
    if h.startswith("Commemoratio"):
        return None, None, re.sub(r"^Commemoratio\s*", "", h)
    for pat, la, en in ORATION:
        if re.match(pat, h):
            return la, en, None
    m = re.match(r"^Pro (Octava|Octavæ|Dominica|Dominicam) ?(.*)$", h)
    if m:
        of = octave_of(m.group(2)) if "Octav" in m.group(1) else None
        return f"de {m.group(1).replace('Octavæ', 'Octava')} {m.group(2)}".strip(), (
            f"of the Octave of {of}" if of else f"of the {m.group(1).lower()} {m.group(2)}".strip()), None
    return h, h, None


ORDINAL_LA = {2: "2a", 3: "3a", 4: "4a", 5: "5a", 6: "6a"}
ORDINAL_EN = {2: "2nd", 3: "3rd", 4: "4th", 5: "5th", 6: "6th"}


# Names whose English DO does not pair with the Latin in the engine's pages (spelling variants).
NAMES_EN = {
    "In Presentatione Beatæ Mariæ Virginis": "The Presentation of Our Lady",
    "S. Alfonsi Mariæ de Ligorio Episc. Conf. et Eccles. Doct.": "St Alphonsus Liguori, Bishop, Confessor and Doctor",
    "S. Appolloniæ Virginis et Martyris": "St Apollonia, Virgin and Martyr",
    "S. Dionysii Epíscopi, Rustici et Eleutherii Martyrum": "SS Denis, Bishop, Rusticus and Eleutherius, Martyrs",
    "S. Dorothæ Virginis et Martyris": "St Dorothy, Virgin and Martyr",
    "S. Margaritæ Mariæ Alaquoque Virginis": "St Margaret Mary Alacoque, Virgin",
    "S. Margaritæ, Virg. et Mart.": "St Margaret, Virgin and Martyr",
    "S. Pauli": "St Paul",
    "S. Pauli Apostoli": "St Paul the Apostle",
    "S. Priscæ Virginis": "St Prisca, Virgin",
    "Ss. Mart. Vitalis et Agricolæ": "SS Vitalis and Agricola, Martyrs",
    "Ss. Sergii, Bacchi, Marcelli et Apuleji Martyrum": "SS Sergius, Bacchus, Marcellus and Apuleius, Martyrs",
    "Vigiliæ Immaculatæ Conceptionis": "the Vigil of the Immaculate Conception",
    "pro Octava S. Joseph": "of the Octave of St Joseph",
}

# The colour as printed at the head of each day: a swatch of the vestment colour and its
# abbreviation in that colour (\vest is defined in ordo_build.py's template).
VESTMENT = {"albus": r"\vest{alb}{alb.}", "ruber": r"\vest{rub}{rub.}", "viridis": r"\vest{vir}{vir.}",
            "violaceus": r"\vest{viol}{viol.}", "niger": r"\vest{nig}{nig.}",
            "rosaceus": r"\vest{ros}{ros.} \textit{vel} \vest{viol}{viol.}"}
