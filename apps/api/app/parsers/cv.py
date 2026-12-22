"""Section-aware facts from a CV.

Only explicit statements become facts, each with the exact line it came from. Nothing is inferred
from absence: a CV without a GPA or a test score yields no GPA or test score. A language level a
candidate states about themselves (for example "English (C1)") is recorded as self-reported; it is
never treated as an official certificate.
"""

import re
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
SECTIONS = {
    "summary": r"summary|profile|about me|objective",
    "contact": r"contact(?: information)?|personal (?:details|information)",
    "education": r"education(?:al background)?|academic background",
    "experience": r"(?:work |professional )?experience|employment(?: history)?|internships?",
    "projects": r"projects?",
    "certificates": r"certificates?|certifications?|courses|licen[cs]es",
    "skills": r"(?:technical |soft |core )?skills|competencies",
    "languages": r"languages?",
    "research": r"research|publications?",
    "awards": r"awards?|honou?rs|achievements",
    "volunteering": r"volunteer(?:ing)?|activities",
    "references": r"references?",
}
MONTH = {
    m: i + 1
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    )
}
DATE_RANGE = re.compile(
    r"(?:(?P<m1>[A-Za-z]{3,9})\.?,?\s+)?(?P<y1>(?:19|20)\d{2})\s*[-–—]\s*(?:(?:(?P<m2>[A-Za-z]{3,9})\.?,?\s+)?"
    r"(?P<y2>(?:19|20)\d{2})|(?P<open>present|current|now|ongoing|today|expected))",
    re.I,
)
OPEN_START = re.compile(
    r"(?P<m1>[A-Za-z]{3,9})\.?,?\s+(?P<y1>(?:19|20)\d{2})\s*[-–—]\s*(?P<open>present|current|now)",
    re.I,
)


def collapse_spacing(line):
    """'L Y O N , F R A N C E' → 'LYON, FRANCE' (letter-spaced headings)."""
    if re.fullmatch(r"(?:\S ){4,}\S", line):
        return re.sub(r"\s*,\s*", ", ", re.sub(r"(?<=\S) (?=\S)", "", line.replace("  ", "\0")))
    return line


def heading(line):
    text = line.strip().rstrip(":").strip()
    if not text or len(text) > 40 or not (text.isupper() or text.istitle()):
        return None
    for name, pattern in SECTIONS.items():
        if re.fullmatch(pattern, text, re.I):
            return name
    return None


def month_number(word):
    return MONTH.get((word or "")[:3].lower())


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
    lines = [(p["page"], ln.strip()) for p in pages for ln in p["text"].splitlines() if ln.strip()]
    if not lines:
        return facts, extras

    # Name: the first short line that looks like a person's name.
    for page, line in lines[:6]:
        words = line.split()
        if (
            2 <= len(words) <= 4
            and not re.search(r"[\d@/:|]", line)
            and not heading(line)
            and not re.fullmatch(r"(?:curriculum vitae|r[ée]sum[ée]|cv)(?: of)?", line, re.I)
            and all(w[:1].isupper() for w in words)
        ):
            facts.append(fact("name", " ".join(w.capitalize() for w in words), page, line, 0.85))
            break
    # Location: a "City, Country" header line (often letter-spaced).
    for page, line in lines[:8]:
        collapsed = collapse_spacing(line)
        match = re.search(r"([A-Za-zÀ-ÿ.'-]{2,40}),\s*([A-Za-zÀ-ÿ .'-]{2,40})$", collapsed)
        if match and match.group(2).strip().lower() in COUNTRY_NAMES:
            facts.append(
                fact(
                    "location_country",
                    COUNTRY_NAMES[match.group(2).strip().lower()],
                    page,
                    line,
                    0.85,
                )
            )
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
            r"(?:nationality|citizenship)\s*:\s*([A-Za-z ]{3,30})|"
            r"(?:\d{2}[- ]years?[- ]old|\bI am an?)\s+(" + "|".join(DEMONYMS) + r")\b",
            line,
            re.I,
        )
        if nationality:
            raw = (nationality.group(1) or nationality.group(2)).strip().lower()
            country = DEMONYMS.get(raw) or COUNTRY_NAMES.get(raw)
            if country:
                facts.append(fact("nationality", country, page, line, 0.85))
        for language in LANGUAGE_NAMES:
            match = re.search(rf"\b{language}\b\s*[:(–-]\s*([^)\n]{{0,40}})", line)
            if not match:
                continue
            detail = match.group(1)
            level = re.search(CEFR, detail)
            value = (
                level.group(1).upper()
                if level
                else "NATIVE"
                if re.search(r"native|mother tongue", detail, re.I)
                else None
            )
            extras["languages"].append({"language": language, "level": value, "snippet": line})
            if value:
                facts.append(fact(f"language_level:{language.lower()}", value, page, line, 0.85))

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
    for index, (page, line) in enumerate(education):
        level = re.search(
            r"\b(undergraduate|bachelor(?:'s)?|b\.?\s?sc|bsc|b\.?eng|beng|master(?:'s)?|m\.?\s?sc|"
            r"msc|ph\.?d|doctor(?:ate)?)\b",
            line,
            re.I,
        )
        if not level:
            continue
        word = level.group(1).lower()
        degree = (
            "Master"
            if word.startswith("m")
            else "Doctorate"
            if word.startswith(("ph", "doc"))
            else "Bachelor"
        )
        parts = [p.strip() for p in line.split(",")]
        institution = next(
            (p for p in parts if re.search(r"universit|institute|college|school|academy", p, re.I)),
            "",
        )
        field = ""
        after = line[level.end() :].lstrip(".")
        field_match = re.match(
            r"\s*(?:'s|’s)?\s*(?:degree\b)?\s*(?:\((?:hons?|honou?rs)\.?\))?\s*"
            r"(?:of science\b|of engineering\b|of arts\b)?\s*(?:\((?:hons?|honou?rs)\.?\))?\s*"
            r"(?:,|\bin\b|\bof\b|-|–|:)?\s*([A-Za-z][^,|(\d]+)",
            after,
            re.I,
        )
        if field_match and not re.search(
            r"universit|institute|college|school|academy|^(?:at|from|degree|student|graduate|with|"
            r"present|expected)\b|^(?:" + "|".join(MONTH) + r")[a-z]*\W*$",
            field_match.group(1).strip(),
            re.I,
        ):
            field = re.split(r"\s+(?:at|from)\s+|\s[-–—]\s", field_match.group(1))[0]
            # "Bachelor of Technology in Mechanical Engineering": the subject follows "in".
            field = re.split(r"\bin\s+", field)[-1].strip(" .:-–—")
        dates_line = " ".join(ln for _, ln in education[index : index + 3])
        dates = DATE_RANGE.search(dates_line)
        status = None
        if dates and dates.group("open"):
            status = "in_progress"
        elif dates and dates.group("y2"):
            status = "completed" if int(dates.group("y2")) <= today.year else "in_progress"
        if (
            re.search(
                r"final (?:semester|year)|currently (?:studying|completing|pursuing|enrolled)|"
                r"expected graduation|graduating in",
                text_all,
                re.I,
            )
            and status != "completed"
        ):
            status = "in_progress"
        first = not extras["education"]
        if first:
            facts.append(fact("degree", degree, page, line, 0.9))
        if first and field:
            facts.append(fact("field_of_study", field, page, line, 0.9))
        if first and institution:
            facts.append(fact("institution", institution, page, line, 0.9))
        if first and status:
            snippet = dates.group(0) if dates else line
            evidence_line = next(
                (ln for _, ln in education[index : index + 3] if snippet in ln), line
            )
            facts.append(fact("degree_status", status, page, evidence_line, 0.85))
        extras["education"].append(
            {
                "degree": degree,
                "field": field,
                "institution": institution,
                "dates": dates.group(0) if dates else "",
                "status": status,
                "source_page": page,
                "end_year": int(dates.group("y2")) if dates and dates.group("y2") else None,
                "end_month": month_number(dates.group("m2"))
                if dates and dates.group("y2")
                else None,
                "line": line,
            }
        )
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
    total_months = 0
    spans = []  # (first month index, month index after the last month)
    for index, (page, line) in enumerate(experience_lines):
        role = re.match(r"([^,|]{0,60}?(?:intern|engineer|developer|assistant|analyst|manager|"
                        r"consultant|specialist|officer|researcher|technician|administrator|"
                        r"lead|designer|scientist|teacher|tutor)\w*)(?:\s+(?:at|@)\s+[^,|]{2,60}?)?\s*[,|–-]",
                        line, re.I)  # fmt: skip
        if not role:
            continue
        window = " ".join(ln for _, ln in experience_lines[index : index + 2])
        span = DATE_RANGE.search(window) or OPEN_START.search(window)
        months = None
        if span:
            start_month = month_number(span.group("m1")) or 1
            start = (int(span.group("y1")), start_month)
            # A closed range runs to the end of its last month (Jan-Dec 2025 = 12 months); an open
            # range counts the whole months elapsed until today.
            if span.groupdict().get("open"):
                end, inclusive = (today.year, today.month), 0
            else:
                end, inclusive = (int(span.group("y2")), month_number(span.group("m2")) or 12), 1
            months = max(0, (end[0] - start[0]) * 12 + end[1] - start[1] + inclusive)
            total_months += months
            spans.append((start[0] * 12 + start[1] - 1, end[0] * 12 + end[1] - 1 + inclusive))
        internship = bool(re.search(r"\bintern(?:ship)?\b", line, re.I))
        facts.append(fact("experience", line, page, line, 0.9))
        extras["experience"].append(
            {
                "title": role.group(1).strip(),
                "line": line,
                "dates": span.group(0) if span else "",
                "months": months,
                "internship": internship,
                "source_page": page,
            }
        )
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
            return sum(max(0, end - max(begin, start_index)) for begin, end in spans)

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
