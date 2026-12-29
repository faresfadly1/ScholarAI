"""Section-aware facts from a CV.

Only explicit statements become facts, each with the exact line it came from. Nothing is inferred
from absence: a CV without a GPA or a test score yields no GPA or test score. A language level a
candidate states about themselves (for example "English (C1)") is recorded as self-reported; it is
never treated as an official certificate.
"""

import re
import unicodedata
from datetime import date

from app.schemas.contracts import ExtractedFact

DEMONYMS = {
    "egyptian": "Egypt", "turkish": "Turkey", "german": "Germany", "hungarian": "Hungary",
    "indian": "India", "pakistani": "Pakistan", "nigerian": "Nigeria", "kenyan": "Kenya",
    "ghanaian": "Ghana", "moroccan": "Morocco", "tunisian": "Tunisia", "algerian": "Algeria",
    "jordanian": "Jordan", "lebanese": "Lebanon", "syrian": "Syria", "iraqi": "Iraq",
    "indonesian": "Indonesia", "vietnamese": "Vietnam", "chinese": "China", "brazilian": "Brazil",
    "mexican": "Mexico", "korean": "Korea", "japanese": "Japan", "american": "United States",
    "british": "United Kingdom", "french": "France", "italian": "Italy", "spanish": "Spain",
    "sudanese": "Sudan", "yemeni": "Yemen", "palestinian": "Palestine", "libyan": "Libya",
    "omani": "Oman", "bangladeshi": "Bangladesh", "ethiopian": "Ethiopia", "iranian": "Iran",
    "saudi": "Saudi Arabia", "emirati": "United Arab Emirates", "kazakh": "Kazakhstan",
    "azerbaijani": "Azerbaijan", "ukrainian": "Ukraine", "filipino": "Philippines",
    "malaysian": "Malaysia",
    "afghan": "Afghanistan", "albanian": "Albania", "argentine": "Argentina",
    "argentinian": "Argentina", "armenian": "Armenia", "australian": "Australia",
    "austrian": "Austria", "belarusian": "Belarus", "belgian": "Belgium", "bolivian": "Bolivia",
    "bosnian": "Bosnia and Herzegovina", "bulgarian": "Bulgaria", "burmese": "Myanmar",
    "cambodian": "Cambodia", "cameroonian": "Cameroon", "canadian": "Canada", "chilean": "Chile",
    "colombian": "Colombia", "congolese": "Congo", "croatian": "Croatia", "cuban": "Cuba",
    "czech": "Czech Republic", "danish": "Denmark", "dutch": "Netherlands",
    "ecuadorian": "Ecuador", "eritrean": "Eritrea", "estonian": "Estonia", "finnish": "Finland",
    "georgian": "Georgia", "greek": "Greece", "guatemalan": "Guatemala", "irish": "Ireland",
    "israeli": "Israel", "ivorian": "Côte d'Ivoire", "kuwaiti": "Kuwait", "kyrgyz": "Kyrgyzstan",
    "latvian": "Latvia", "lithuanian": "Lithuania", "macedonian": "North Macedonia",
    "malawian": "Malawi", "malian": "Mali", "mauritanian": "Mauritania", "moldovan": "Moldova",
    "mongolian": "Mongolia", "montenegrin": "Montenegro", "mozambican": "Mozambique",
    "namibian": "Namibia", "nepalese": "Nepal", "nepali": "Nepal", "nicaraguan": "Nicaragua",
    "nigerien": "Niger", "norwegian": "Norway", "paraguayan": "Paraguay", "peruvian": "Peru",
    "polish": "Poland", "portuguese": "Portugal", "qatari": "Qatar", "romanian": "Romania",
    "russian": "Russia", "rwandan": "Rwanda", "senegalese": "Senegal", "serbian": "Serbia",
    "slovak": "Slovakia", "slovenian": "Slovenia", "somali": "Somalia",
    "south african": "South Africa", "sri lankan": "Sri Lanka", "swedish": "Sweden",
    "swiss": "Switzerland", "tajik": "Tajikistan", "tanzanian": "Tanzania", "thai": "Thailand",
    "turkmen": "Turkmenistan", "ugandan": "Uganda", "uruguayan": "Uruguay", "uzbek": "Uzbekistan",
    "venezuelan": "Venezuela", "zambian": "Zambia", "zimbabwean": "Zimbabwe",
    "bahraini": "Bahrain", "beninese": "Benin", "botswanan": "Botswana", "gambian": "Gambia",
    "guinean": "Guinea", "haitian": "Haiti", "honduran": "Honduras", "jamaican": "Jamaica",
    "kosovar": "Kosovo", "laotian": "Laos", "liberian": "Liberia", "malagasy": "Madagascar",
    "salvadoran": "El Salvador", "sierra leonean": "Sierra Leone", "south sudanese": "South Sudan",
    "togolese": "Togo", "burkinabe": "Burkina Faso", "chadian": "Chad", "costa rican": "Costa Rica",
    "dominican": "Dominican Republic", "fijian": "Fiji", "panamanian": "Panama",
    "new zealander": "New Zealand", "singaporean": "Singapore", "taiwanese": "Taiwan",
}  # fmt: skip
COUNTRY_NAMES = {v.lower(): v for v in DEMONYMS.values()} | {
    "türkiye": "Turkey", "turkiye": "Turkey", "uk": "United Kingdom", "usa": "United States",
}  # fmt: skip
LANGUAGE_NAMES = [
    "Arabic", "English", "Turkish", "German", "French", "Spanish", "Italian", "Hungarian",
    "Russian", "Chinese", "Japanese", "Korean", "Persian", "Urdu", "Hindi", "Portuguese", "Dutch",
    "Swahili", "Serbian", "Croatian", "Bosnian", "Vietnamese", "Indonesian", "Malay", "Thai",
    "Polish", "Ukrainian", "Romanian", "Greek", "Bengali", "Punjabi", "Tamil", "Amharic", "Hausa",
    "Yoruba", "Igbo", "Somali", "Kurdish", "Pashto", "Dari", "Farsi", "Hebrew", "Swedish",
    "Norwegian", "Danish", "Finnish", "Czech", "Slovak", "Bulgarian", "Albanian", "Georgian",
    "Armenian", "Azerbaijani", "Kazakh", "Uzbek", "Mongolian", "Nepali", "Sinhala", "Tagalog",
    "Filipino", "Mandarin", "Cantonese", "Berber", "Tigrinya", "Wolof", "Zulu", "Afrikaans",
]  # fmt: skip
CEFR = r"\b([ABC][12])\b"
# Matched against folded text: lower case, no accents, "&" read as "and".
SECTIONS = {
    "summary": r"(?:professional |career |personal )?(?:summary|profile|statement|objective)s?|about me|ozet|hakkimda",
    "contact": r"contact(?: information| details)?|personal (?:details|information|data)|iletisim|"
    r"kisisel bilgiler",
    "education": r"education(?:al)?(?: background| history| qualifications?| and (?:training|qualifications?))?|"
    r"academic (?:background|qualifications?|history|record)|qualifications|studies|"
    r"egitim(?: bilgileri| durumu)?|ogrenim|التعليم|المؤهلات(?: العلميه)?",
    "experience": r"(?:(?:work|professional|relevant|career) )?(?:experiences?|history|background)|"
    r"employment(?: history| record)?|work|career(?: history)?|internships|"
    r"(?:is|mesleki) deneyim(?:i|leri)?|deneyim(?:ler)?|is tecrubesi|stajlar?|الخبرات?(?: العمليه)?",
    "projects": r"(?:(?:academic|personal|selected) )?projects?|projeler",
    "certificates": r"(?:language )?certificates?|certifications?(?: and training)?|courses(?: and training)?|"
    r"trainings?|licen[cs]es|(?:language )?tests?|test scores|sertifikalar?",
    "skills": r"(?:(?:technical|soft|core|key|computer|digital|it) )?skills|competenc(?:ies|es)|software|"
    r"yetenekler|beceriler|المهارات",
    "languages": r"languages?(?: skills| proficiency)?|(?:yabanci )?dil(?:ler)?|اللغات",
    "research": r"research(?: experience| interests)?|publications?|yayinlar",
    "awards": r"(?:awards?|honou?rs|achievements|scholarships)(?: and (?:awards?|honou?rs|achievements|scholarships))?|oduller",
    "volunteering": r"volunteer(?:ing)?(?: work| experience)?|voluntary work|(?:extracurricular )?activities|"
    r"organi[sz]ations|memberships|gonullu\w*(?: calismalar\w*)?",
    "interests": r"interests|hobbies(?: and interests)?|ilgi alanlari",
    "references": r"refere(?:nces?|es)|referanslar",
}
MONTH = {
    m: i + 1
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    )
}
MONTH |= {
    "oca": 1,
    "sub": 2,
    "nis": 4,
    "haz": 6,
    "tem": 7,
    "agu": 8,
    "eyl": 9,
    "eki": 10,
    "kas": 11,
    "ara": 12,
}  # Turkish; "mar" and "may" are the same in both languages
OPEN_WORDS = (
    r"present|current(?:ly)?|now|ongoing|today|expected|to date|in progress|halen|devam|günümüz"
)
_START = r"(?:(?P<m1>[^\W\d_]{3,9})\.?,?\s+|(?P<n1>0?[1-9]|1[0-2])[/.])?(?P<y1>(?:19|20)\d{2})"
_END = r"(?:(?P<m2>[^\W\d_]{3,9})\.?,?\s+|(?P<n2>0?[1-9]|1[0-2])[/.])?(?P<y2>(?:19|20)\d{2})"
DATE_RANGE = re.compile(
    rf"{_START}\s*(?:[-–—]|to|until)\s*(?:{_END}(?P<planned>\s*\(?expected)?|(?P<open>{OPEN_WORDS}))",
    re.I,
)
# Some PDFs lose the dash: a line that is only "2020 2021" or "Jan 2019 Present" is a range.
LOST_DASH = re.compile(
    r"^((?:[A-Za-z]{3,9}\.?\s+)?(?:19|20)\d{2})\s+((?:[A-Za-z]{3,9}\.?\s+)?(?:19|20)\d{2}|present|current)$",
    re.I,
)
GRADUATED = re.compile(
    r"(?P<planned>expected(?: graduation)?|graduating|anticipated)?\W*"
    r"(?P<done>graduated|graduation(?: date)?|completed|awarded|conferred|mezuniyet)?\W*(?:in|:)?\s*"
    r"(?P<m2>[^\W\d_]{3,9})?\.?,?\s*(?P<y2>(?:19|20)\d{2})",
    re.I,
)
DEGREE_WORD = re.compile(
    r"(?<![A-Za-z])(?P<doctorate>ph\.?\s?d\b|doctor(?:ate)?\b(?! of medicine)|doktora)|"
    r"(?P<master>master(?:'s|’s)?\b|m\.\s?sc\b|msc\b|m\.?\s?eng\b|m\.\s?a\.|mba\b|m\.?phil\b|"
    r"mlitt\b|mres\b|llm\b|m\.?\s?tech\b|m\.?\s?ed\b|(?-i:MA|MS|MPA|MPP|MPH|MFA)\b(?!\s*\(hon)(?=,| in | [A-Z])|"
    r"y[üu]ksek lisans)|"
    r"(?P<bachelor>undergraduate(?! stud)|bachelor(?:'s|’s)?\b|b\.?\s?sc\b|b\.?\s?eng\b|b\.\s?a\.|b\.\s?s\.|"
    r"(?-i:MA)\b(?=\s*\(hon)|ba\b(?= (?:in|\())|bs\b(?= in)|bba\b|b\.?\s?tech\b|licence\b|lisans\b)",
    re.I,
)
BULLET = r"\s*[•●▪◦‣*·–-]\s"
SCHOOL = (
    r"universit|üniversite|institut|college|school|academy|akademi|polytechnic|politecnic|جامعة"
)
ROLE = (
    r"intern|engineer|developer|assistant|analyst|manager|consultant|specialist|officer|researcher|"
    r"technician|administrator|lead|designer|scientist|teacher|tutor|nurse|doctor|lecturer|editor|"
    r"accountant|coordinator|supervisor|architect|programmer|director|clerk|representative|"
    r"mühendis|uzman|stajyer|öğretmen|asistan"
)
SELF_LEVEL = r"native|mother tongue|first language|ana ?dil"
#: A score someone hopes for is not a score.
PLANNED_TEST = re.compile(
    r"target|aim|goal|plan|hop(?:e|ing)|expect|prepar|will (?:take|sit)|going to|scheduled|booked|"
    r"mock|practi[cs]e|hedef|objective",
    re.I,
)
LOCAL_LANGUAGES = {
    "Türkçe": "Turkish", "İngilizce": "English", "Almanca": "German", "Fransızca": "French",
    "Arapça": "Arabic", "Rusça": "Russian", "İspanyolca": "Spanish", "İtalyanca": "Italian",
    "Korece": "Korean", "Japonca": "Japanese", "Çince": "Chinese", "Farsça": "Persian",
}  # fmt: skip


def folded(text):
    """Lower case without accents, so that "EĞİTİM", "Eğitim" and "egitim" are one word."""
    text = unicodedata.normalize("NFKD", text.replace("ı", "i").replace("İ", "I")).lower()
    return "".join(c for c in text if not unicodedata.combining(c))


def collapse_spacing(line):
    """'L Y O N , F R A N C E' → 'LYON, FRANCE' (letter-spaced headings)."""
    if re.fullmatch(r"(?:\S ){4,}\S", line):
        return re.sub(r"\s*,\s*", ", ", re.sub(r"(?<=\S) (?=\S)", "", line.replace("  ", "\0")))
    return line


def heading(line):
    text = re.sub(r"[\s_=*•·:–—-]+$", "", line.strip()).strip()  # also "EDUCATION ______"
    if not text or len(text) > 45 or not (text[0].isupper() or not text[0].isascii()):
        return None
    plain = re.sub(r"\s+", " ", folded(text).replace("&", "and"))
    for name, pattern in SECTIONS.items():
        if re.fullmatch(pattern, plain):
            return name
    return None


def split_heading(line):
    """'PERSONAL INFORMATION Katie Smith' → the heading and the text that follows it."""
    capitals = re.match(r"((?:[^\W\d_a-zß-öø-ÿ]{2,}(?:\s+|$)){1,4})(?=\S*[a-zß-öø-ÿ])", line)
    if capitals and heading(capitals.group(1)) and line[capitals.end() :].strip():
        return [capitals.group(1).strip(), line[capitals.end() :].strip()]
    return [line]


def only_dates(line):
    match = DATE_RANGE.search(line)
    return bool(match) and not re.search(r"\w", line[: match.start()] + line[match.end() :])


def month_number(word):
    return MONTH.get(folded(word or "")[:3])


def range_ends(match):
    """((year, month or None), the same for the end or None while it is still going on)."""
    g = match.groupdict()
    start = (int(g["y1"]), int(g["n1"]) if g.get("n1") else month_number(g.get("m1")))
    if not g.get("y2"):
        return start, None
    return start, (int(g["y2"]), int(g["n2"]) if g.get("n2") else month_number(g.get("m2")))


def birth_date(text):
    """A labelled birth date as YYYY-MM-DD, or None when day and month could be swapped."""
    text = text.strip()
    if m := re.match(r"((?:19|20)\d{2})-(\d{2})-(\d{2})\b", text):
        year, month, day = (int(g) for g in m.groups())
    elif m := re.match(
        r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+((?:19|20)\d{2})\b", text
    ):
        year, month, day = int(m.group(3)), month_number(m.group(2)), int(m.group(1))
    elif m := re.match(
        r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+((?:19|20)\d{2})\b", text
    ):
        year, month, day = int(m.group(3)), month_number(m.group(1)), int(m.group(2))
    elif m := re.match(r"(\d{1,2})[/.-](\d{1,2})[/.-]((?:19|20)\d{2})\b", text):
        first, second, year = (int(g) for g in m.groups())
        if first <= 12 and second <= 12 and first != second:
            return None
        day, month = (first, second) if first > 12 or first == second else (second, first)
    else:
        return None
    try:
        return date(year, month or 0, day).isoformat()
    except ValueError:
        return None


def fact(key, value, page, snippet, confidence=0.9):
    return ExtractedFact(
        key=key, value=value, page=page, snippet=snippet.strip()[:500], confidence=confidence
    )


def cv_facts(pages, today=None):
    today = today or date.today()
    facts, extras = (
        [],
        {
            "education": [],
            "experience": [],
            "projects": [],
            "certifications": [],
            "languages": [],
        },
    )
    lines = [
        (p["page"], part)
        for p in pages
        for ln in p["text"].splitlines()
        if ln.strip()
        for part in split_heading(LOST_DASH.sub(r"\1 – \2", ln.strip()))
    ]
    if not lines:
        return facts, extras

    # Name: a labelled line, or the first short piece of the header that looks like a person's name.
    title = r"curriculum vitae|resume|cv|ozgecmis|europass|personal details"
    for page, line in lines[:8]:
        labelled = re.match(r"(?:full )?name\s*:\s*(.+)$", line, re.I)
        piece = (labelled.group(1) if labelled else re.split(r"\s*[|•]\s*", line)[0]).strip()
        words = piece.split()
        if (
            2 <= len(words) <= 5
            and not re.search(r"[\d@/:,]|\.$", piece)
            and not heading(piece)
            and not re.fullmatch(rf"(?:{title})(?: of)?", folded(piece))
            and not re.search(SCHOOL + r"|\b(?:and|of|for|citizen)\b", piece, re.I)
            and all(w[:1].isupper() for w in words)
        ):
            name = " ".join(w.capitalize() for w in words) if piece.isupper() else piece
            facts.append(fact("name", name, page, line, 0.85))
            break
    # Location: "City, Country" in the header, in a header made of pieces, or on a line of its own.
    section = None
    for index, (page, line) in enumerate(lines):
        section = heading(line) or section
        for piece in re.split(r"\s*[|•]\s*", collapse_spacing(line)):
            match = re.search(r"([^\W\d_][^\W\d_.' -]{1,40}),\s*([^\W\d_][^\d,|]{1,40})$", piece)
            country = COUNTRY_NAMES.get(match.group(2).strip().lower()) if match else None
            whole = match and match.group(0) == piece
            if not country and index < 8 and re.search(r"\d", piece):  # an address line
                last = re.search(r"(?:^|[\s,/])([^\W\d_]+(?: [^\W\d_]+)?)$", piece)
                words = last.group(1).lower() if last else ""
                country = COUNTRY_NAMES.get(words) or COUNTRY_NAMES.get(words.split(" ")[-1])
            if country and (
                index < 8 and section in (None, "contact") or whole and section == "contact"
            ):
                facts.append(fact("location_country", country, page, line, 0.85))
                break
        else:
            continue
        break

    text_all = "\n".join(line for _, line in lines)
    for page, line in lines:
        age = re.search(r"\b(\d{2})[- ]years?[- ]old\b|\bAge\s*:\s*(\d{2})\b", line, re.I)
        if age:
            facts.append(fact("age", int(age.group(1) or age.group(2)), page, line, 0.85))
        birth = re.match(
            r"(?:date of birth|birth ?date|born(?: on)?|d\.?o\.?b\.?)\s*:?\s*(.+)$", line, re.I
        )
        if birth and (born := birth_date(birth.group(1))):
            facts.append(fact("date_of_birth", born, page, line, 0.9))
        nationality = re.search(
            r"(?:nationality|citizenship|uyru[gğ]u?)\s*:\s*([A-Za-zÀ-ÿ ]{3,30})|"
            r"(?:\d{2}[- ]years?[- ]old|\bI am an?)\s+(" + "|".join(DEMONYMS) + r")\b|"
            r"\b(" + "|".join(DEMONYMS) + r") (?:citizen|national)\b|"
            r"\b(?:nationality|citizenship)\s+(" + "|".join(DEMONYMS) + r")\b",
            line,
            re.I,
        )
        if nationality:
            raw = next(g for g in nationality.groups() if g).strip().lower()
            country = DEMONYMS.get(raw) or COUNTRY_NAMES.get(raw)
            if country:
                facts.append(fact("nationality", country, page, line, 0.85))
        spoken = [(x, x) for x in LANGUAGE_NAMES] + list(LOCAL_LANGUAGES.items())
        for word, language in spoken:
            match = re.search(
                rf"\b{word}\b(?:\s*[:(|–-]\s*|\s+(?={CEFR}|{SELF_LEVEL}))([^),;\n]{{0,40}})", line
            )
            if not match:
                continue
            detail = match.groups()[-1]
            level = re.search(CEFR, detail)
            value = (
                level.group(1).upper()
                if level
                else "NATIVE"
                if re.search(SELF_LEVEL, detail, re.I)
                else None
            )
            extras["languages"].append({"language": language, "level": value, "snippet": line})
            if value:
                facts.append(fact(f"language_level:{language.lower()}", value, page, line, 0.85))

    # "Mother tongue" with the languages next to it or on the following line.
    for index, (page, line) in enumerate(lines):
        label = re.match(
            r"(?:mother tongue|native language|ana dil[i]?)(?:\(s\)|s)?\s*:?\s*(.*)$", line, re.I
        )
        if not label:
            continue
        rest = label.group(1) or (lines[index + 1][1] if index + 1 < len(lines) else "")
        for word in re.split(r"\s*(?:,|/|;|\band\b)\s*", rest):
            if word.strip() in LANGUAGE_NAMES:
                key = f"language_level:{word.strip().lower()}"
                facts.append(fact(key, "NATIVE", page, f"{label.group(0)} {word}", 0.85))

    # Section walk.
    section = None
    entries = []
    for page, line in lines:
        name = heading(line)
        if name:
            section = name
            continue
        if section:
            entries.append((section, page, line))

    education = [(p, ln) for s, p, ln in entries if s == "education"]
    starts = [
        i
        for i, (_, ln) in enumerate(education)
        if (m := DEGREE_WORD.search(ln))
        and not re.match(BULLET, ln)
        and not re.search(r"\b(?:my|his|her|their)\s+$", ln[: m.start()], re.I)
    ]
    for number, index in enumerate(starts):
        page, line = education[index]
        level = DEGREE_WORD.search(line)
        degree = level.lastgroup.capitalize()
        # The entry runs to the next degree. A school named on the line above belongs to it when
        # the CV puts the school first.
        until = starts[number + 1] if number + 1 < len(starts) else len(education)
        dates_first = only_dates(education[index - 1][1]) if index else False
        if dates_first and until < len(education) and only_dates(education[until - 1][1]):
            until -= 1
        own = [ln for _, ln in education[index : min(until, index + 4)]]
        above = education[index - 1][1] if index and index - 1 not in starts else ""
        school_first = bool(re.search(SCHOOL, above, re.I)) and (
            number == 0 or re.search(SCHOOL, education[starts[0] - 1][1] if starts[0] else "", re.I)
        )
        if school_first and number + 1 < len(starts) and len(own) > 1:
            own = [x for i, x in enumerate(own) if i == 0 or not re.search(SCHOOL, x, re.I)]
        institution = next(
            (
                piece.strip()
                for ln in [line, *([above] if school_first else []), *own[1:]]
                for piece in re.split(r"[,|]|\s[–—-]\s", ln)
                if re.search(SCHOOL, piece, re.I) and len(piece.split()) > 1
            ),
            "",
        )
        institution = re.sub(r"^(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}\W*", "", institution)
        field = ""
        after = line[level.end() :].lstrip(".")
        inner = re.match(
            r"\s*of (?:science|engineering|arts|technology)\s*\(([^)\d]{4,60})\)", after, re.I
        )
        if inner and not re.match(r"hons?\b|honou?rs", inner.group(1), re.I):
            field = inner.group(1).strip()
        if "|" in after:  # "MSc Film, Media and Arts | University": commas belong to the subject
            whole = re.sub(r"^\W*(?:in|of|\((?:hons?|honou?rs)\.?\))?\s*", "", after, flags=re.I)
            whole = whole.split("|")[0].strip(" .:-–—,")
            if (
                len(whole) > 2
                and not re.search(SCHOOL + r"|\d", whole, re.I)
                and "|" in line[level.end() :]
            ):
                field = field or re.sub(
                    r"^(?:science|engineering|arts)\s+in\s+", "", whole, flags=re.I
                )
        field_match = re.match(
            r"\s*(?:'s|’s|\))?\s*(?:degree\b)?\s*(?:\((?:hons?|honou?rs)\.?\))?\s*"
            r"(?:of science\b|of engineering\b|of arts\b)?\s*(?:\((?:hons?|honou?rs)\.?\))?\s*"
            r"(?:,|\bin\b|\bof\b|-|–|:|\|)?\s*([^\W\d_][^,|(\d—]+)",
            after,
            re.I,
        )
        if (
            not field
            and field_match
            and not re.search(
                SCHOOL + r"|^(?:at|from|degree|student|graduate|with|"
                r"present|expected)\b|^(?:" + "|".join(MONTH) + r")[a-z]*\W*$",
                field_match.group(1).strip(),
                re.I,
            )
        ):
            field = re.split(r"\s+(?:at|from)\s+|\s[-–—]\s", field_match.group(1))[0]
            # "Bachelor of Technology in Mechanical Engineering": the subject follows "in".
            field = re.split(r"\bin\s+", field)[-1].strip(" .:-–—")
        near = [above, *own] if dates_first else own
        span = next((m for ln in near if (m := DATE_RANGE.search(ln))), None)
        if not span and above and not (number and index - 1 == starts[number - 1]):
            span = DATE_RANGE.search(above) if school_first else None
        single = None
        if not span:
            single = next(
                (
                    m
                    for ln in own
                    for m in GRADUATED.finditer(ln)
                    if m.group("planned") or m.group("done")
                ),
                None,
            )
        end = range_ends(span)[1] if span else None
        if single:
            end = (int(single.group("y2")), month_number(single.group("m2")))
        found = span or single
        planned = bool(found and (found.group("planned") or span and span.group("open")))
        status = None
        if end:
            # A date in the current year without a month is taken as completed, as before.
            later = (end[0], end[1] or 1) > (today.year, today.month)
            status = "in_progress" if later or planned else "completed"
        elif planned:
            status = "in_progress"
        if (
            re.search(
                r"final[- ](?:semester|year)|currently (?:studying|completing|pursuing|enrolled)|"
                r"expected graduation|graduating in",
                text_all,
                re.I,
            )
            and status != "completed"
        ):
            status = "in_progress"
        dates = found.group(0).strip(" ,.;:()") if found else ""
        extras["education"].append(
            {
                "degree": degree,
                "field": field,
                "institution": institution,
                "dates": dates,
                "status": status,
                "source_page": page,
                "end_year": end[0] if end else None,
                "end_month": end[1] if end else None,
                "line": line,
                "date_line": next((ln for ln in [*own, above] if dates and dates in ln), line),
            }
        )
    # Requirements refer to the most recent degree. CVs list it first, unless the dates say
    # otherwise ("oldest first" layouts).
    if extras["education"] and all(e["end_year"] or e["status"] for e in extras["education"]):
        extras["education"].sort(
            key=lambda e: -(9999 if e["status"] == "in_progress" else e["end_year"])
        )
    if extras["education"]:
        e = extras["education"][0]
        facts.append(fact("degree", e["degree"], e["source_page"], e["line"], 0.9))
        for key in ("field", "institution"):
            if e[key]:
                name = "field_of_study" if key == "field" else key
                snippet = e["line"] if e[key] in e["line"] else e[key]
                facts.append(fact(name, e[key], e["source_page"], snippet, 0.9))
        if e["status"]:
            facts.append(fact("degree_status", e["status"], e["source_page"], e["date_line"], 0.85))
    # The most recent (first listed) degree is the one level/field/status requirements refer to;
    # later degrees only add graduation years.
    reference = None
    for entry in extras["education"]:
        if reference is None:
            reference = entry
        elif entry["degree"]:
            facts.append(fact("degree", entry["degree"], entry["source_page"], entry["line"], 0.9))
        if entry["status"] == "completed" and entry["end_year"]:
            facts.append(fact("graduation_year", entry["end_year"], entry["source_page"],
                              entry["dates"] or entry["line"], 0.85))  # fmt: skip

    experience_lines = [(p, ln) for s, p, ln in entries if s == "experience"]
    spans = []  # (first month index, month index after the last month)
    ranges = {
        i: m
        for i, (_, ln) in enumerate(experience_lines)
        if (m := DATE_RANGE.search(ln)) and "©" not in ln and not re.match(BULLET, ln)
    }
    used = set()

    def words_left(i):
        """What a line says besides its dates."""
        rest = DATE_RANGE.sub(" ", experience_lines[i][1])
        return re.sub(r"[\W\d_]+", " ", rest).strip()

    for index, (page, line) in enumerate(experience_lines):
        role = re.match(rf"[^,|]{{0,60}}?(?:{ROLE})\w*", line, re.I)
        dated = index in ranges and index not in used
        if dated and len(words_left(index)) >= 4:
            title_at = index
        elif dated:
            # Dates on their own line: the job is named above them, or below when they come first.
            before = [
                i for i in (index - 1, index - 2) if i >= 0 and i not in used and i not in ranges
            ]
            below = [i for i in (index + 1,) if i < len(experience_lines) and i not in ranges]
            named = [i for i in before + below if re.search(ROLE, experience_lines[i][1], re.I)]
            candidates = named or before[:1] or below
            if not candidates:
                continue
            title_at = candidates[0]
            used.update(i for i in before if i >= title_at)
        elif (
            role
            and not re.match(BULLET, line)
            and index not in used
            and not any(i in ranges and i not in used for i in (index + 1, index + 2))
            and re.search(rf"(?:{ROLE})\w*(?:\s+(?:at|@)\s+[^,|]{{2,60}}?)?\s*[,|–-]", line, re.I)
        ):
            title_at = index  # a job without dates
        else:
            continue
        span = ranges.get(index) if dated else None
        used.update((title_at, index))
        months = None
        if span:
            (year, month), end = range_ends(span)
            begin = year * 12 + (month or 1) - 1
            # A closed range runs to the end of its last month (Jan-Dec 2025 = 12 months); an open
            # range counts the whole months elapsed until today.
            stop = (
                today.year * 12 + today.month - 1 if end is None else end[0] * 12 + (end[1] or 12)
            )
            stop = min(stop, max(begin, today.year * 12 + today.month))
            months = max(0, stop - begin)
            spans.append((begin, stop))
        page, line = experience_lines[title_at]
        internship = bool(re.search(r"\bintern(?:ship)?\b|stajyer", line, re.I))
        facts.append(fact("experience", line, page, line, 0.9))
        extras["experience"].append(
            {
                "title": re.split(r"\s*[,|]|\s[–—-]\s", DATE_RANGE.sub("", line).strip(" :-–—|"))[
                    0
                ],
                "line": line,
                "dates": span.group(0) if span else "",
                "months": months,
                "internship": internship,
                "source_page": page,
            }
        )
    # Two jobs at the same time count once.
    total_months, reached = 0, 0
    for begin, stop in sorted(spans):
        total_months += max(0, stop - max(begin, reached))
        reached = max(reached, stop)
    if extras["experience"] and any(e["months"] is not None for e in extras["experience"]):
        first = extras["experience"][0]
        facts.append(
            fact(
                "work_experience_months",
                total_months,
                first["source_page"],
                first["dates"] or first["line"],
                0.85,
            )
        )

    # Experience after the first degree. With only a graduation year, the lower bound counts from
    # the end of that year and the upper bound from its start; requirements are decided only when
    # both bounds agree.
    completed = [e for e in extras["education"] if e["status"] == "completed" and e["end_year"]]
    if spans and completed:
        first_degree = min(completed, key=lambda e: (e["end_year"], e["end_month"] or 12))
        year, month = first_degree["end_year"], first_degree["end_month"]
        lower_from = year * 12 + month if month else (year + 1) * 12
        upper_from = year * 12 + month - 1 if month else year * 12

        def after(start_index):
            total, reached = 0, start_index
            for begin, end in sorted(spans):
                total += max(0, end - max(begin, reached))
                reached = max(reached, end)
            return total

        evidence = first_degree["dates"] or first_degree["line"]
        facts.append(fact("work_experience_months_after_degree", after(lower_from),
                          first_degree["source_page"], evidence, 0.8))  # fmt: skip
        facts.append(fact("work_experience_months_after_degree_max", after(upper_from),
                          first_degree["source_page"], evidence, 0.8))  # fmt: skip

    for section, page, line in entries:
        if section == "projects":
            title = re.match(r"([A-Z0-9][A-Z0-9 &.'-]{2,60})\s*\|\s*(.+)$", line)
            if title:
                facts.append(fact("projects", title.group(1).strip().title(), page, line, 0.85))
                extras["projects"].append(title.group(1).strip().title())
        elif section == "certificates":
            cert = re.match(r"(.{4,90}?),\s*(Cisco|DataCamp|Coursera|Udemy|Google|Microsoft|"
                            r"IBM|AWS|Amazon|Meta|edX|Oracle|[A-Z][\w&.]+(?: [A-Z][\w&.]+)?)\s*$",
                            line)  # fmt: skip
            if cert:
                facts.append(fact("certifications", line, page, line, 0.85))
                extras["certifications"].append(line)
        elif section == "skills" and len(line) <= 60 and not re.search(r"\d{4}", line):
            facts.append(fact("soft_skills" if not re.search(r"python|java|sql|c\+\+", line, re.I)
                              else "skills", line, page, line, 0.85))  # fmt: skip
    return facts, extras
