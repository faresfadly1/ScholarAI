"""Deterministic, section-aware extraction of scholarship requirements.

Only text inside eligibility, requirement and document sections becomes a requirement. Selection
criteria become preferences; organisation descriptions, funding, contact and navigation text are
ignored. Every criterion keeps an exact source excerpt (``source_text``) so it can be cited.
Ambiguous or conditional wording becomes ``manual_review`` instead of a guessed rule, and a source
without requirements yields no criteria (never a placeholder requirement).
"""

import re

from app.parsers.documents import SKILLS
from app.schemas.contracts import Criterion

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "a": 1, "an": 1,
}  # fmt: skip
MONTHS = {
    m: i + 1
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ]  # fmt: skip
    )
}
DOC_NAMES = [
    (r"curriculum vitae|\bcv\b|résumé|\bresume\b", "CV"),
    (
        r"transcripts?(?: of records)?|overview of grades|"
        r"(?<!strong )(?<!excellent )(?<!good )(?<!outstanding )academic records?",
        "Transcript",
    ),
    (
        r"letters? of recomm?endation|recomm?endation letters?|letters? of reference|"
        r"reference letters?",
        "Recommendation letter",
    ),
    (
        r"statement of purpose|\bsop\b|motivation letter|letters? of motivation|personal statement|"
        r"motivational letter|statement about academic and personal reasons",
        "Statement of Purpose",
    ),
    (r"\bpassport\b", "Passport"),
    (
        r"(?:university |bachelor'?s? |higher education |final )?degree certificates?|\bdiplomas?\b|"
        r"graduation certificate",
        "Diploma",
    ),
    (
        r"(?:proof|certificate)s? of (?:your )?(?:english |german |language )?(?:language )?"
        r"(?:proficiency|knowledge|skills)|language certificates?|proof of english|"
        r"proof of (?:adequate )?language skills|language (?:test )?results?",
        "Language certificate",
    ),
    (r"certificates? of employment|employment certificates?", "Employment certificate"),
    (r"letter of admission|admission letter|unconditional offer", "Letter of admission"),
]
COUNTRIES = {
    "egypt": ["egypt"], "turkey": ["turkey", "türkiye", "turkiye"], "germany": ["germany"],
    "hungary": ["hungary"], "united kingdom": ["united kingdom"], "india": ["india"],
    "pakistan": ["pakistan"], "nigeria": ["nigeria"], "kenya": ["kenya"], "ghana": ["ghana"],
    "morocco": ["morocco"], "tunisia": ["tunisia", "tunisian"], "algeria": ["algeria"],
    "jordan": ["jordan"], "lebanon": ["lebanon", "lebanese"], "syria": ["syria", "syrian"],
    "iraq": ["iraq"], "indonesia": ["indonesia"], "vietnam": ["vietnam", "viet nam"],
    "china": ["china"], "brazil": ["brazil"], "mexico": ["mexico", "mexican"],
    "korea": ["korea"], "japan": ["japan"], "united states": ["united states"],
    "france": ["france"], "italy": ["italy"], "spain": ["spain"], "sudan": ["sudan"],
    "yemen": ["yemen"], "palestine": ["palestine"], "libya": ["libya"], "oman": ["oman"],
    "bangladesh": ["bangladesh"], "ethiopia": ["ethiopia"], "iran": ["iran"],
    "kazakhstan": ["kazakhstan"], "azerbaijan": ["azerbaijan"], "ukraine": ["ukraine"],
    "south africa": ["south africa"], "philippines": ["philippines"], "malaysia": ["malaysia"],
}  # fmt: skip
EU = [
    "Austria", "Belgium", "Bulgaria", "Croatia", "Cyprus", "Czech Republic", "Czechia", "Denmark",
    "Estonia", "Finland", "France", "Germany", "Greece", "Hungary", "Ireland", "Italy", "Latvia",
    "Lithuania", "Luxembourg", "Malta", "Netherlands", "Poland", "Portugal", "Romania", "Slovakia",
    "Slovenia", "Spain", "Sweden",
]  # fmt: skip
EEA_ONLY = ["Iceland", "Liechtenstein", "Norway"]
# A list of subjects is recognised by at least one word that names a subject area.
SUBJECT = re.compile(
    r"scien(?:ce|ces)\b|engineering|informatics|computing|physics|chemistry|biolog|biotech|"
    r"geolog|geograph|mathematic|statistic|economic|finance|business|management|\blaw\b|medicine|"
    r"pharmac|nursing|psycholog|sociolog|philosoph|\bhistory\b|linguistic|literature|humanities|"
    r"\barts\b|architecture|agricultur|ecolog|electronics|robotics|mechatronics|education|"
    r"journalism|communication|politic|international relations|\w+ studies|technology|design",
    re.I,
)
CEFR = ["A1", "A2", "B1", "B2", "C1", "C2"]
LANGUAGES = ["english", "german", "french", "hungarian", "turkish", "spanish", "italian", "dutch"]
# Facts the engine can resolve as one rule even if a source repeats them.
UNIQUE_KEYS = {
    "degree", "field_of_study", "years_since_degree", "work_experience_months", "residence",
    "nationality", "language_proof", "academic_standing", "age",
}  # fmt: skip

REQUIREMENT_HEADING = re.compile(
    r"eligib|requirement|who can apply|who may apply|qualifications?\b|admission|prerequisite|"
    r"entry criteria|criteria for applicants|previous education|academic background|"
    r"educational background|required education|^bachelor|^(?:first |university )?degree$|"
    r"academic excellence|academic level|english skills|language tests?\b|english proficiency|"
    r"english test|\bgrades?\b|language skills|language of stud|english language|"
    r"language proficiency|required degree|applicant profile|conditions of application|"
    r"you must|work experience|voraussetzung",
    re.I,
)
DOCUMENT_HEADING = re.compile(
    r"documents?\b|motivation letter|recomm?endation letters?|what to submit|bewerbungsunterlagen",
    re.I,
)
SELECTION_HEADING = re.compile(
    r"selection|how we select|assessment|evaluation process|auswahl", re.I
)
IGNORE_HEADING = re.compile(
    r"objective|about|who we are|^value|benefit|what can be funded|duration|contact|consult|news|"
    r"faq|frequently|privacy|cookie|overview|mission|history|partner universit|study finder|"
    r"life as|living costs|tuition fees|financial|what does .* cover|apply now|"
    r"application (?:process|procedure|timeline|platform|form|guide|location)|timeline|useful|"
    r"learn more|further (?:guidance|information)|technical requirements|"
    r"submitting an application|portal|rights and obligations|scholarship agreement|"
    r"curriculum|studying|apply for an award|are you ready|dos and don|medical certificate|"
    r"general information|scholarship information|holders|deadline",
    re.I,
)
# Duties after an award, and statements about how an application is handled, are not
# eligibility requirements.
OBLIGATION = re.compile(
    r"scholarship holders?\b|\bawardees?\b|nominated (?:applicants|candidates)|"
    r"during (?:the|their|your) stud|after the award|if (?:you are )?awarded|"
    r"upon arrival|will (?:lose|be reduced)|stipend will|must attend the course|"
    r"minimum credit requirement|during the funding period|lose (?:their|your) scholarship|"
    r"^-?\s*if you have not yet received|selected (?:applicants|candidates) (?:have|will|must)|"
    r"by the time of (?:your|the) interview|"
    r"after (?:returning|the scholarship)",
    re.I,
)
INFO = re.compile(
    r"^(?:-\s*)?(?:please (?:note|read|check|refer|see|visit|also)|for (?:further|more|detailed) "
    r"(?:information|details)|further information|more information|in the section|"
    r"you can find|see also|note:|important:|for information on)|"
    r"must meet (?:our|the|all(?: of)?(?: the)?|these)? ?(?:eligibility|following|criteria|"
    r"admission requirements|entry requirements)|"
    r"the following certificates|certificates can be submitted|are usually eligible|"
    r"incomplete applications|complete applications|ineligible applications|the application has no additional costs|"
    r"you (?:yourself )?are responsible for|apply (?:to the study programmes )?(?:directly )?"
    r"(?:in|through|via) the online|online application system|"
    # How to fill in the form is an instruction, not something the applicant must hold.
    r"in the (?:empty|blank) space|should not indicate the same|"
    r"up to the applicants? to (?:decide|choose)|"
    # Names for upload files and questions of the application form are not conditions.
    r"^\W*[\w.<>\[\]()-]*(?: [\w.-]+){0,3}\.(?:pdf|docx?|jpe?g|png)\.?$|^[^.]{12,}\?$",
    re.I,
)
EXEMPTION = re.compile(
    r"\bwaived?\b|\bexempt(?:ed|ion)?\b|\bdo(?:es)? not (?:require|need) (?:an? |any |to )|"
    r"\bis (?:also )?not required\b",
    re.I,
)
AMBIGUOUS = re.compile(
    r"\bunless\b|\bexcept\b|not required|not mandatory|at most|no more than|"
    r"maximum.*(?:gpa|toefl|ielts)",
    re.I,
)
PREFERRED = re.compile(
    r"preferred|recommended|desirable|advantage|an asset|optional|is a plus|"
    r"will be considered positively",
    re.I,
)
CONDITIONAL = re.compile(
    r"^(?:-\s*)?(?:however,?\s+)?(?:for (?:study )?(?:courses|programmes?|programs?|applicants?|candidates?) "
    r"(?:in|from|taught|who|with)|if (?:the|you|your)\b|in case|where applicable|"
    r"applicants from (?:the )?(?:people|artistic))",
    re.I,
)
APPLICANT_MODAL = re.compile(
    r"\b(?:you|applicants?|candidates?|students?|the applicant)\b[^.]{0,40}\b(?:must|should|shall|"
    r"need to|needs to|are required|is required|have to|has to)\b|"
    r"\bmust (?:have|hold|be|provide|submit|show|prove)\b|\bcannot be considered\b|"
    r"\bnot eligible\b|\bineligible\b|\bis (?:required|mandatory)\b|\bto be eligible\b|\bis a requirement\b",
    re.I,
)
STRONG_SECTION = re.compile(r"must|eligib|requirement|who can apply|not eligible", re.I)
LANGUAGE_PROOF = re.compile(
    r"proof of (?:your )?(?:level of )?(?:\w+ )?(?:language )?proficiency|"
    r"proof of (?:english|german|adequate language|knowledge of language)|"
    r"prove (?:that )?(?:they|you) have sufficient (?:fluency|proficiency|knowledge)|"
    r"(?:sufficient|adequate) (?:command|knowledge) of (?:the )?(?:english|german)|"
    r"language certificate|certificate of (?:english|language) proficiency|"
    r"level of proficiency in the language",
    re.I,
)


CONDITION_WORDS = re.compile(
    r"\bdegree|bachelor|master'?’?s\b|diploma|\bgpa\b|\bgrades?\b|\bects\b|credits|\bexperience|"
    r"proficien|nationalit|citizen|resident|\bage\b|years? old|\brequired\b|requires?\b|compulsory|"
    r"mandatory|\bminimum\b|at least|\bmust\b|\bshould\b|\bneed to\b|have to\b|eligible|"
    r"ielts|toefl",
    re.I,
)
SECTION_MINIMUM = re.compile(
    r"\b(?:no|each|every|all|any|individual|per)\s+(?:\w+\s+){0,3}?(?:band|section|component|"
    r"sub-?\s?(?:score|test|section|band)|score|part|skill|module|element)s?\b|\bminimum sub-?|"
    r"\b(?:listen|read|writ|speak)(?:ing|e)?\b[^.\n]{0,12}\d|"
    r"\d (?:points )?in (?:listening|reading|writing|speaking)\b",
    re.I,
)


OTHER_TEST = re.compile(
    r"\b(?:PTE|Pearson|Duolingo|Cambridge|TOEIC|Linguaskill|LanguageCert|CAE|CPE|OLS|"
    r"medium of instruction|Certificate of (?:Advanced|Proficiency in) English)\b",
    re.I,
)
# Plausible minimum scores. A TOEFL number under 40 is a section score, a date or the 1-6 scale;
# one above 120 belongs to the old paper or computer based test.
TEST_RANGE = {"toefl": (40, 120), "ielts": (4, 9)}


def test_score(sentence, test, lowest, highest):
    """The overall minimum given for a test, with the text before it (comparison words) and after
    it (section minimums), or (None, "", "")."""
    names = r"TOEFL|IELTS|" + OTHER_TEST.pattern
    for name in re.finditer(test, sentence, re.I):
        rest = sentence[name.end() :]
        other = next(
            (m for m in re.finditer(names, rest, re.I) if m.group(0).lower() != test), None
        )
        segment = rest[: other.start()] if other else rest
        for number_match in re.finditer(
            r"(?<![\d/])(?<!\d[.,])\d{1,3}(?:[.,]\d)?(?![\d/]|[.,]\d)", segment[:160]
        ):
            value = float(number_match.group(0).replace(",", "."))
            near = segment[number_match.end() :][:12]
            if (
                lowest <= value <= highest
                and (test == "ielts" or value == int(value))
                and not re.match(r"\s*(?:" + "|".join(m[:3] for m in MONTHS) + r"|years?|months?|%)", near, re.I)
                and not re.search(r"(?:" + "|".join(m[:3] for m in MONTHS) + r")[a-z]*\.?\s*$",
                                  segment[: number_match.start()], re.I)
            ):  # fmt: skip
                return value, segment[: number_match.start()], segment[number_match.end() :][:160]
    return None, "", ""


def field_list(sentence):
    """Subjects named after 'in' ('in computer science, software engineering or equivalent').
    Returns [] unless the phrase really is a list of subjects."""
    for match in re.finditer(
        r"\bin\s+(?:(?:the |one of the )?(?:following )?(?:fields?|areas?|subjects?|disciplines?)"
        r"(?:\s+(?:of|such as|like|including)\s+|\s*:\s*))?",
        sentence,
    ):
        phrase = re.split(
            r"[.;:]|\s\(|\b(?:with|from|at|before|by|obtained|awarded|is|are|must|who|that|which|"
            r"earned|issued|received|awarded|equivalent to)\b",
            sentence[match.end() :],
            maxsplit=1,
        )[0]
        # "environmental science/engineering" and "urban/regional planning" share a word.
        phrase = re.sub(r"\b(\w+) (\w+)/\s?(engineering|sciences?)\b", r"\1 \2, \1 \3", phrase)
        phrase = re.sub(r"(?<!\w )\b(\w+)/\s?(\w+) (\w+)", r"\1 \3, \2 \3", phrase)
        names = []
        for part in re.split(r",|/|\n|\bor\b|\band\b", phrase):
            name = re.sub(r"^(?:an?|the|any)\s+", "", part.strip(" -"), flags=re.I)
            if (
                2 < len(name) < 60
                and len(name.split()) <= 5
                and not re.search(
                    r"related|similar|equivalent|relevant|comparable|adjacent|other\b|field|subject|"
                    r"disciplin",
                    name,
                    re.I,
                )
            ):
                names.append(name)
        if names and SUBJECT.search(names[0]):
            return names
    return []


def numeric_comparison(prefix):
    """Preserve explicit comparison direction and strictness from the source."""
    if re.search(r"<=|≤|at most|no more than|maximum", prefix, re.I):
        return "numeric_max", "<="
    if re.search(r"<|below|less than", prefix, re.I) and not re.search(
        r"no less than", prefix, re.I
    ):
        return "numeric_max", "<"
    if re.search(r">=|≥|at least|no less than|minimum", prefix, re.I):
        return "numeric_min", ">="
    if re.search(r">|above|greater than|more than", prefix, re.I):
        return "numeric_min", ">"
    return "numeric_min", ">="


def number(word):
    word = word.lower().strip().replace(",", "")
    return float(word) if re.fullmatch(r"\d+(?:\.\d+)?", word) else WORD_NUMBERS.get(word)


def month_end(month, year):
    import calendar

    return f"{year:04d}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}"


def sentences(line):
    """Split a source line into sentences that are exact substrings of the line."""
    parts, start = [], 0
    for match in re.finditer(r"(?<=[a-z0-9)%’'\"][.;!?])\s+(?=[A-Z(])", line):
        if re.search(
            r"\b(?:e\.g|i\.e|etc|approx|incl|max|min|no|vs|cf|ca|resp)\.$",
            line[: match.start()],
            re.I,
        ):
            continue
        parts.append(line[start : match.start()])
        start = match.end()
    parts.append(line[start:])
    return [p.strip() for p in parts if len(p.strip()) >= 4]


BULLET_CHARS = "➢•▪●◦○■□✓–o"
PDF_HEADING = re.compile(
    r"^(\d+(?:\.\d+)*)\.?\s+(?!(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\b)([A-Z][^.]{2,70})$"
)


def reflow_document_text(text):
    """Join a PDF's hard-wrapped lines into paragraphs and list items so that a requirement
    sentence stays together. Numbered short lines become '## ' headings and bullet glyphs '- '
    items. The result is what ScholarAI stores and cites, so every citation is an exact excerpt."""
    out, paragraph, pending_marker, bullet_next = [], "", None, False

    def flush():
        nonlocal paragraph
        if paragraph.strip():
            out.append(paragraph.strip())
        paragraph = ""

    for raw in text.splitlines():
        line = raw.strip()
        marker = re.fullmatch(r"\[\[page \d+\]\]", line)
        if marker:
            if not paragraph or re.search(r"[.:;!?]$", paragraph):
                flush()
                out.append(line)
            else:
                pending_marker = line
            continue
        if (
            not line
            or re.fullmatch(r"page \d+\s*/\s*\d+", line, re.I)
            or re.fullmatch(r"\d{1,3}", line)
        ):
            if not line and paragraph and re.search(r"[.:;!?]$", paragraph):
                flush()
            continue
        if line in {"-", "–", "•", "➢", "o"}:
            flush()
            bullet_next = True
            continue
        heading = PDF_HEADING.match(line)
        if heading and not line.endswith((",", ";")) and not re.search(r"\.{4,}", line):
            flush()
            if pending_marker:
                out.append(pending_marker)
                pending_marker = None
            out.append(f"## {heading.group(1)}. {heading.group(2).strip()}")
            continue
        if re.search(r"\.{4,}\s*\d+$", line):  # table of contents entry
            continue
        starts_item = bullet_next or (line[0] in BULLET_CHARS and len(line) > 2 and line[1] == " ")
        if starts_item:
            flush()
            if pending_marker:
                out.append(pending_marker)
                pending_marker = None
            body = line[2:].strip() if line[0] in BULLET_CHARS and line[1:2] == " " else line
            paragraph = "- " + body
            bullet_next = False
            continue
        if paragraph and (
            not re.search(r"[.:!?]$", paragraph) or line[:1].islower() or line[:1].isdigit()
        ):
            if paragraph.endswith("-") and paragraph[-2:-1].isalpha() and line[:1].islower():
                paragraph = paragraph + line
            else:
                paragraph = paragraph + " " + line
            continue
        flush()
        if pending_marker:
            out.append(pending_marker)
            pending_marker = None
        paragraph = line
    flush()
    if pending_marker:
        out.append(pending_marker)
    return "\n".join(out)


def heading_text(line):
    if line.startswith("## "):
        return line[3:].strip()
    bare = line.strip().rstrip(":")
    if (
        line.strip().endswith(":")
        and not line.startswith("- ")
        and len(bare) <= 70
        and (
            re.match(r"(?:required |application )?documents?\b", bare, re.I)
            or (
                len(bare.split()) <= 6
                and section_mode(bare) in {"requirements", "exclusion", "selection", "documents"}
            )
        )
    ):
        return bare
    return None


def section_mode(title):
    if re.search(r"not eligible|non-eligib|ineligib|exclusion", title, re.I):
        return "exclusion"
    if SELECTION_HEADING.search(title) and not REQUIREMENT_HEADING.search(title):
        return "selection"
    if re.search(r"in this section", title, re.I):
        return "other"
    if REQUIREMENT_HEADING.search(title) and not IGNORE_HEADING.search(title):
        return "requirements"
    if DOCUMENT_HEADING.search(title):
        return "documents"
    if REQUIREMENT_HEADING.search(title):
        return "requirements"
    if IGNORE_HEADING.search(title):
        return "ignore"
    return "other"


class Extractor:
    def __init__(self, text):
        self.text = text
        self.criteria = []
        self.seen = set()
        self.sections = []
        self.section_index = 0
        self.source_index = 0
        self.page = None
        self.strong = False
        self.optional_block = False
        self.section_text = {}
        self.understood = False
        self.unread = 0  # sentences shown for manual reading

    # ------------------------------------------------------------------ recording
    def add(self, source, category, kind, key="", value=None, *, mandatory=True, **kw):
        self.understood = True
        conditions = dict(kw.pop("conditions", {}))
        if self.source_index:
            conditions["source_index"] = self.source_index
        exclusion = bool(conditions.get("exclusion"))
        if kind == "document_required":
            for i, existing in enumerate(self.criteria):
                if (
                    existing.criterion_type == kind
                    and existing.key == key
                    and existing.mandatory == mandatory
                ):
                    if (value or 1) > (existing.required_value or 1):
                        self.criteria[i] = existing.model_copy(update={"required_value": value})
                    return
        signature = (category, kind, key, str(value), source)
        if signature in self.seen:
            return
        self.seen.add(signature)
        if key in UNIQUE_KEYS and not exclusion:
            for i, existing in enumerate(self.criteria):
                if (
                    existing.key == key
                    and existing.mandatory == mandatory
                    and bool(existing.conditions.get("exclusion")) == exclusion
                    and existing.category == category
                ):
                    merged = {**existing.conditions, **conditions}
                    vague = {"manual_review", "evidence_review"}
                    if existing.criterion_type in vague and kind not in vague:
                        self.criteria.pop(i)  # a measurable rule replaces a vague duplicate
                        conditions = merged
                        break
                    self.criteria[i] = existing.model_copy(update={"conditions": merged})
                    return
        title = kw.pop("title", source.lstrip("- ").strip()[:160])
        self.criteria.append(
            Criterion(
                source_text=source,
                source_page=self.page,
                mandatory=mandatory,
                title=title,
                description=source.lstrip("- ").strip(),
                category=category,
                criterion_type=kind,
                key=key,
                required_value=value,
                conditions={**conditions, "section": self.section_index},
                **kw,
            )
        )

    # ------------------------------------------------------------------ classifiers
    def language(self, s, low, mandatory, extra):
        found = False
        for test, (low_bound, high_bound) in TEST_RANGE.items():
            value, before, after = test_score(s, test, low_bound, high_bound)
            if value is None:
                continue
            kind, operator = numeric_comparison(re.sub(r"\([^)]*\)", "", before))
            conditions = dict(extra)
            if SECTION_MINIMUM.search(after):
                conditions["section_minimum"] = True
            self.add(s, "language", kind, test, value, operator=operator,
                     mandatory=mandatory, conditions=conditions,
                     title=f"{test.upper()} {operator} {value:g}"
                     + (" and a minimum in each section" if "section_minimum" in conditions
                        else ""))  # fmt: skip
            found = True
        if found:
            return True
        level = re.search(
            r"\b("
            + "|".join(LANGUAGES)
            + r")\b[^.]{0,60}?\b("
            + "|".join(CEFR)
            + r")\b|\b("
            + "|".join(CEFR)
            + r")\b[^.]{0,30}?\b("
            + "|".join(LANGUAGES)
            + r")\b",
            s,
            re.I,
        )
        if level:
            lang = (level.group(1) or level.group(4)).lower()
            cefr = (level.group(2) or level.group(3)).upper()
            if lang != "english" and not (
                APPLICANT_MODAL.search(s)
                or re.search(r"\b(?:is|are) (?:required|mandatory)\b", low)
            ):
                # e.g. "applicants with at least B2 Hungarian" describes one study track only.
                self.add(s, "other", "manual_review", mandatory=False, confidence=0.5,
                         conditions={**extra, "conditional": True},
                         title=f"Only for some programmes: {lang.title()} at {cefr}")  # fmt: skip
                return True
            self.add(s, "language", "language_level", f"language_level:{lang}", cefr,
                     mandatory=mandatory, conditions=extra,
                     title=f"{lang.title()} at CEFR {cefr} or higher")  # fmt: skip
            return True
        ability = re.search(
            r"(?:excellent|very good|good|strong|fluent|proficient|advanced)\s+(?:\w+\s+){0,5}?("
            + "|".join(LANGUAGES)
            + r")\b|\bfluen(?:t|cy) in ("
            + "|".join(LANGUAGES)
            + r")\b",
            low,
        )
        if ability and not LANGUAGE_PROOF.search(s):
            lang = ability.group(1) or ability.group(2)
            self.add(s, "language", "evidence_review", f"language_ability:{lang}", s,
                     mandatory=mandatory, conditions=extra)  # fmt: skip
            return True
        if LANGUAGE_PROOF.search(s) and not re.search(r"\bwaived?\b|exempt", low):
            self.add(s, "language", "evidence_review", "language_proof", None, mandatory=mandatory,
                     conditions=extra,
                     title="Official proof of proficiency in the language of instruction")  # fmt: skip
            return True
        return False

    def gpa(self, s, low, mandatory, extra):
        share = re.search(
            r"(?:GPA|grade point average)[^.%]{0,60}?(\d{2,3})\s?% of (?:the )?(?:scale|maximum)",
            s,
            re.I,
        )
        if share:
            self.add(s, "academic", "numeric_min", "gpa", float(share.group(1)), unit="%",
                     operator=">=", mandatory=mandatory, conditions=extra,
                     title=f"GPA of at least {share.group(1)}% of the scale maximum")  # fmt: skip
            return True
        match = re.search(
            r"(?:GPA|grade point average|CGPA)[^\d\n]{0,30}(\d+(?:\.\d+)?)"
            r"(?:\s*(?:/|out of)\s*(\d+(?:\.\d+)?)|\s+(?:on|in)\s+an?\s+(\d+(?:\.\d+)?)"
            r"(?:\s*-?\s*point)?\s+scale)?",
            s,
            re.I,
        )
        if match:
            kind, operator = numeric_comparison(s[: match.start(1)])
            unit = match.group(2) or match.group(3) or ""
            self.add(s, "academic", kind, "gpa", float(match.group(1)), unit=unit,
                     operator=operator, mandatory=mandatory, conditions=extra,
                     title=f"GPA {operator} {float(match.group(1)):g}"
                     + (f" / {unit}" if unit else ""))  # fmt: skip
            return True
        if re.search(
            r"upper third|top third|top (?:performance )?third|top \d+ ?%|above[- ]average|"
            r"grade average|excellent (?:academic )?(?:records?|results)|ects grad|"
            r"high qualification|very good (?:grades|results)|"
            r"(?:strong|excellent|outstanding|good) academic (?:record|background|performance)",
            low,
        ):
            self.add(s, "academic", "evidence_review", "academic_standing", s,
                     mandatory=mandatory, conditions=extra,
                     title="Academic results: " + s.lstrip("- ")[:120])  # fmt: skip
            return True
        return False

    def experience(self, s, low, mandatory, extra):
        match = re.search(
            r"(\d+(?:\.\d+)?|one|two|three|four|five|six)\s*(?:\+\s*)?(?:full[- ])?years?['’]?"
            r"(?:\s+of)?(?:\s+(?:relevant|related|professional|full-time|post-?graduate|work|"
            r"working|practical|paid|[a-z]+-related))*\s+(?:work(?:ing)?\s+|professional\s+)?"
            r"(?:experience|employment)",
            low,
        )
        if not match:  # "working experience equivalent to two years full-time after your degree"
            match = re.search(
                r"(?:work(?:ing)?|professional) experience (?:equivalent to |of )?(?:at least |"
                r"a minimum of )?(\d+(?:\.\d+)?|one|two|three|four|five|six) years?",
                low,
            )
        hours = re.search(r"(\d[\d,]*)\s*hours of (?:\w+ )?(?:work|professional) experience", low)
        if not match and not hours:
            return False
        if match:
            months, label = number(match.group(1)) * 12, f"{match.group(1)} years"
        else:
            total = int(hours.group(1).replace(",", ""))
            months, label = round(total / 35 / 52 * 12, 1), f"{total:,} hours"
        after = bool(
            re.search(
                r"(?:after|since) (?:completing |the completion of |obtaining |graduating |"
                r"finishing |earning |receiving )?"
                r"(?:from )?(?:the |your |their |an? )?(?:first |undergraduate |bachelor'?’?s? |"
                r"university )?(?:academic )?(?:degree|bachelor|graduation|studies)",
                low,
            )
        )
        # "development-related employment": the length can be checked, the kind of work cannot.
        special = re.search(r"\b(?!work-|job-|study-)[a-z]+-related\b", low)
        self.add(s, "experience", "numeric_min", "work_experience_months", float(months),
                 operator=">=", mandatory=mandatory,
                 conditions={**extra, "after_degree": after,
                             **({"kind": special.group(0)} if special else {})},
                 unit="months",
                 title=f"At least {label} of work experience"
                 + (" after the first degree" if after else ""))  # fmt: skip
        return True

    def degree_age(self, s, low, mandatory, extra):
        match = re.search(
            r"(?:degree|diploma|graduat)[^.]{0,80}?(?:not (?:date back |be )?(?:more|older) than|"
            r"no (?:more|older) than|within (?:the )?(?:last|past))\s+(\w+)\s+years",
            low,
        )
        if not match or number(match.group(1)) is None:
            return False
        years = number(match.group(1))
        self.add(s, "graduation", "numeric_max", "years_since_degree", years, operator="<=",
                 mandatory=mandatory, conditions=extra,
                 title=f"Most recent degree not older than {years:g} years")  # fmt: skip
        return True

    def degree(self, s, low, mandatory, extra):
        degree = re.search(
            r"bachelor|first (?:academic |university )?degree|undergraduate (?:degree|studies)|"
            r"b\.\s?sc|\bbsc\b|\bb\.?eng\b|diplom\b|university degree|master'?’?s degree",
            low,
        )
        if not degree or not re.search(
            r"\bhold|\bhave\b|\bhas\b|completed?|obtained|finished|graduat|degree in|holder|"
            r"applicants? with|must|require|eligible|earned|"
            r"\bholding\b|degree \([^)]*\) in|^-?\s*(?:an? )?(?:bachelor|master)'?s?\b(?: or [\w ]+)? degree|"
            r"(?:bachelor|master)'?s? students? in\b",
            low,
        ):
            return False
        level = (
            "Master"
            if re.search(r"master'?’?s degree", low)
            and not re.search(r"bachelor|undergraduate", low)
            else "Bachelor"
        )
        conditions = dict(extra)
        if re.search(
            r"at the latest by|by the time|before the (?:start|funding)|upon enrol|"
            r"before (?:the )?(?:programme|program|course) (?:starts|begins)",
            low,
        ):
            conditions["completed_by"] = "programme_start"
        years_before = re.search(
            r"(?:finished|completed|earned|obtained|awarded|received|graduated)[^.]{0,60}?"
            r"(\w+) years (?:before|prior to)",
            low,
        )
        if years_before and number(years_before.group(1)):
            conditions["completed_years_before_deadline"] = number(years_before.group(1))
        if re.search(r"bachelor'?s? students? in\b", low):
            conditions["in_progress_allowed"] = True
        by_month = re.search(
            r"(?:completed|finished|obtained)[^.]{0,60}\bby (" + "|".join(MONTHS) + r") (\d{4})",
            low,
        )
        if by_month:
            conditions["completed_before"] = month_end(
                MONTHS[by_month.group(1)], int(by_month.group(2))
            )
        if re.search(
            r"last year|final[- ]year|final semester|preliminary transcripts|expected to graduate|"
            r"in (?:the )?process (?:of|to)\b|about to (?:complete|obtain|graduate)",
            low,
        ) or re.search(
            r"preliminary transcripts are accepted|final[- ]year students|"
            r"students in their (?:last|final) year",
            self.text,
            re.I,
        ):
            conditions["in_progress_allowed"] = True
        title = f"{level}'s degree"
        if conditions.get("completed_by"):
            title += " completed by the start of the programme"
        elif conditions.get("completed_before"):
            title += f" completed by {conditions['completed_before']}"
        elif conditions.get("completed_years_before_deadline"):
            title += (
                f" completed at least {conditions['completed_years_before_deadline']:g} years "
                "before the deadline"
            )
        self.add(s, "degree", "degree_level", "degree", level, conditions=conditions,
                 mandatory=mandatory, title=title)  # fmt: skip
        fields = re.search(
            r"\bin\s+((?:[A-Z][\w&-]*(?:\s+(?:and\s+)?[A-Z][\w&-]*)*\s*(?:,|\bor\b|\band\b)\s*)+"
            r"(?:or\s+)?(?:an?\s+)?(?:[A-Z][\w&-]*(?:\s+[A-Z][\w&-]*)*|related \w+))",
            s,
        )
        related = bool(
            re.search(
                r"related|similar|appropriate|relevant (?:subject|field)|fields such as|"
                r"equivalent(?! \(?(?:to|in|degree|of)\b)(?!\))",
                low,
            )
        )
        if fields:
            names = [
                f.strip()
                for f in re.split(r",|\bor\b|\band\b", fields.group(1))
                if f.strip() and not re.match(r"(?:an?\s+)?related", f.strip(), re.I)
            ]
            names = [n for n in names if 2 < len(n) < 60]
            # "a degree in Australia, Canada or Ireland" names places, not subjects.
            names = field_list(s) or (names if SUBJECT.search(" ".join(names)) else [])
            if names:
                self.add(s, "field_of_study", "one_of", "field_of_study", names,
                         conditions={**extra, "related_accepted": related}, mandatory=mandatory,
                         title="Field of study: " + ", ".join(names)
                         + (" or a related field" if related else ""))  # fmt: skip
        elif names := field_list(s):
            self.add(s, "field_of_study", "one_of", "field_of_study", names,
                     conditions={**extra, "related_accepted": related}, mandatory=mandatory,
                     title="Field of study: " + ", ".join(names)
                     + (" or a related field" if related else ""))  # fmt: skip
        elif re.search(
            r"(?:related|appropriate|relevant) (?:subject|field|discipline|program)|"
            r"\b(?:subject|field|discipline|area)s? (?:that (?:is|are) )?(?:related|relating|relevant|"
            r"appropriate)\b",
            low,
        ):
            self.add(s, "field_of_study", "evidence_review", "field_of_study", s,
                     mandatory=mandatory, conditions=extra,
                     title="Degree in a related or appropriate subject")  # fmt: skip
        return True

    def residence(self, s, low, mandatory, extra):
        match = re.search(
            r"resident in (?:the |an? )?([a-z][a-z -]+?)\s*(?:for (?:longer|more) than|at the time|"
            r"\(|$|\.|,)",
            low,
        )
        if not match:
            return False
        months = re.search(r"(\d+) months", low)
        country = s[match.start(1) : match.end(1)].strip() if match else ""
        self.add(s, "other", "manual_review", "residence", None, mandatory=mandatory,
                 confidence=0.5, conditions={**extra, "country": country.lower(),
                 "months": int(months.group(1)) if months else None,
                 "at_application": "at the time of application" in low},
                 title=("Not " if extra.get("exclusion") or "cannot" in low else "")
                 + f"resident in {country or 'the stated country'}"
                 + (f" for more than {months.group(1)} months" if months else ""))  # fmt: skip
        return True

    def nationality(self, s, low, mandatory, extra):
        if not re.search(
            r"citizen|nationalit|national of|sending partner|from the following countries|"
            r"eligible countr|countries listed|list of eligible",
            low,
        ):
            return False
        if not extra.get("exclusion") and re.match(
            r"(?:applicants?|candidates?|you)?\W*(?:(?:must|should|may|do(?:es)?|can)\s?)*"
            r"(?:not|never|no)\b[^.]{0,30}\b(?:citizen|national|dual)",
            low.lstrip("- "),
        ):
            # A forbidden (often dual) citizenship is a rule of its own next to the eligible ones.
            self.add(s, "other", "manual_review", "citizenship_exclusion", mandatory=mandatory,
                     confidence=0.5, conditions={**extra, "declaration": True})  # fmt: skip
            return True
        countries = sorted(
            {
                c
                for c, names in COUNTRIES.items()
                if any(re.search(r"\b" + re.escape(n) + r"\b", low) for n in names)
            }
        )
        outside = re.search(
            r"(?:outside (?:of )?|non-?\s?)(?:the )?(?:eu\b|european union|eea\b|european economic)",
            low,
        )
        if outside and not extra.get("exclusion"):
            excluded = EU + (EEA_ONLY if re.search(r"\beea\b|economic area", low) else [])
            tail = low[outside.start() :]
            excluded += [
                name
                for name, spelling in [("Switzerland", "switzerland|swiss"), ("Suriname", "surinam"),
                                       ("United Kingdom", "united kingdom|\\buk\\b")]
                if re.search(spelling, tail)
            ]  # fmt: skip
            self.add(s, "nationality", "one_of", "nationality", excluded, mandatory=mandatory,
                     conditions={**extra, "outside": True},
                     title="Citizenship of a country outside the "
                     + ("EU/EEA" if len(excluded) > len(EU) + 2 else "EU"))  # fmt: skip
            return True
        if len(countries) >= 3 and not extra.get("exclusion"):
            # "citizens of A, B, C or D" names every eligible country in the sentence itself; a
            # sentence that points elsewhere ("such as", "the following countries") does not.
            complete = bool(
                re.search(r"(?:citizens?|nationals?) of [a-z ,'-]+\b(?:or|and) [a-z'-]+", low)
                and not re.search(
                    r"such as|e\.g\.|for example|including|among others|"
                    r"following countries|list of|countries listed",
                    low,
                )
            )
            self.add(s, "nationality", "one_of", "nationality", countries, mandatory=mandatory,
                     conditions={**extra, "list_complete": complete},
                     title="Citizenship of a listed eligible country")  # fmt: skip
        else:
            title = (
                "Not excluded: " + s.lstrip("- ")[:140]
                if extra.get("exclusion")
                else "Citizenship of an eligible country (list published separately)"
            )
            self.add(s, "nationality", "manual_review", "nationality", None, mandatory=mandatory,
                     confidence=0.5, conditions=extra, title=title)  # fmt: skip
        return True

    def age(self, s, low, mandatory, extra):
        match = re.search(
            r"(?:under|younger than|below)\s+(\d{2})\b|not (?:be )?older than\s+(\d{2})|"
            r"(?:aged?|age limit)\D{0,15}(\d{2})\s*(?:-|–|to|and)\s*(\d{2})|"
            r"maximum age[^\d]{0,10}(\d{2})|(?:at least|minimum age (?:of )?)\s*(\d{2})\s*years",
            low,
        )
        # "no subscore below 22" and "under 6.5" are test scores, not ages.
        if match and not re.search(r"\bage|\bold(?:er)?\b|\byounger\b|\byears\b", low):
            return False
        if not match or "no upper age limit" in low:
            return False
        if match.group(3):
            self.add(s, "age", "numeric_min", "age", int(match.group(3)), operator=">=",
                     mandatory=mandatory, conditions=extra,
                     title=f"At least {match.group(3)} years old")  # fmt: skip
            self.add(s, "age", "numeric_max", "age_max", int(match.group(4)), operator="<=",
                     mandatory=mandatory, conditions=extra,
                     title=f"At most {match.group(4)} years old")  # fmt: skip
            return True
        value = int(next(g for g in match.groups() if g))
        on = re.search(r"\b(?:on|by|as of|at) (\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})", low)
        if on:
            extra = {
                **extra,
                "on_date": f"{on.group(3)}-{MONTHS[on.group(2)]:02d}-{int(on.group(1)):02d}",
            }
        if (extra.get("exclusion") and match.group(1)) or match.group(6):
            self.add(s, "age", "numeric_min", "age", value, operator=">=", mandatory=mandatory,
                     conditions=extra, title=f"At least {value} years old")  # fmt: skip
        elif match.group(2) or match.group(5):
            self.add(s, "age", "numeric_max", "age_max", value, operator="<=",
                     mandatory=mandatory, conditions=extra,
                     title=f"At most {value} years old")  # fmt: skip
        else:
            self.add(s, "age", "numeric_max", "age_max", value, operator="<",
                     mandatory=mandatory, conditions=extra,
                     title=f"Younger than {value}")  # fmt: skip
        return True

    def documents(self, s, low, mandatory, extra):
        found = False
        for pattern, doc_type in DOC_NAMES:
            if not re.search(pattern, low):
                continue
            if doc_type == "CV" and re.search(r"cv[- ]?based|\bcvs? of\b", low):
                continue
            count = 1
            if doc_type == "Recommendation letter":
                number_match = re.search(
                    r"\b(\d+|one|two|three|four)\s+(?:[\w-]+\s+){0,3}?(?:letters?|recommendations?|"
                    r"references?|referees?)",
                    low,
                )
                if number_match and number(number_match.group(1)):
                    count = int(number(number_match.group(1)))
            later = bool(
                re.search(
                    r"if (?:not yet |already )?(?:available|applicable)|if you have not yet|"
                    r"subsequently|by the time funding starts|before the funding period|"
                    r"upon enrol|only if you are awarded|must bring|not yet received|"
                    r"may be (?:uploaded|submitted) later|can be submitted later",
                    low,
                )
            )
            optional = (
                self.optional_block
                or bool(PREFERRED.search(low))
                or bool(re.search(r"\bfor [\w -]{3,40} only\b|\bonly for\b|if required by", low))
            )
            self.add(s, "documents", "document_required", doc_type, count,
                     mandatory=mandatory and not later and not optional,
                     conditions={**extra, **({"later": True} if later else {})},
                     title=(f"{count} × " if count > 1 else "") + doc_type)  # fmt: skip
            found = True
        return found

    def skills(self, s, low, mandatory, extra):
        skills = [
            skill
            for skill in SKILLS
            if re.search(r"(?<!\w)" + re.escape(skill.lower()) + r"(?!\w)", low)
        ]
        if skills and re.search(
            r"knowledge|skills?|experience|proficien|familiar|programming", low
        ):
            self.add(s, "technical", "semantic_match", "skills", skills, mandatory=mandatory,
                     conditions=extra, title="Technical skills: " + ", ".join(skills))  # fmt: skip
            return True
        return False

    def research(self, s, low, mandatory, extra):
        if re.search(
            r"research experience|\bwet lab\b|publications?\b|peer-reviewed|thesis required|"
            r"research (?:project|background|proposal)",
            low,
        ):
            self.add(s, "research", "evidence_review", "research", s, mandatory=mandatory,
                     conditions=extra)  # fmt: skip
            return True
        return False

    @staticmethod
    def heterogeneous_or(low):
        cleaned = re.sub(
            r"\bor (?:better|higher|above|equivalent|more)\b|\(or equivalent\)", "", low
        )
        return bool(
            re.search(r"\bor\b", cleaned)
            and not ("toefl" in cleaned and "ielts" in cleaned)
            and not re.search(
                r"bachelor|degree|diplom|letters?|transcript|ielts|toefl|cefr|citizen|countr|"
                r"experience|proof|resident|employment|territor",
                cleaned,
            )
        )

    # ------------------------------------------------------------------ driver
    def read(self, s, mode, *, bullet=False, conditional=False):
        """Read one sentence. A sentence that states a condition but matches no rule is kept and
        shown as "not read automatically": nothing the source asks for is dropped silently."""
        self.understood = False
        self.sentence(s, mode, bullet=bullet, conditional=conditional)
        body = s.lstrip("- ").strip()
        if (
            self.understood
            or mode != "requirements"
            or conditional
            or not 20 <= len(body) <= 600
            or body.endswith(":")
            or len(body.split()) < 5  # a heading, not a sentence
            or not CONDITION_WORDS.search(body)
            or INFO.search(body)
            or OBLIGATION.search(s)
            or self.unread >= 12
        ):
            return
        self.unread += 1
        self.add(s, "other", "manual_review", mandatory=False, confidence=0.5,
                 conditions={"conditional": True, "unread": True},
                 title="Not read automatically: " + body[:120])  # fmt: skip

    def sentence(self, s, mode, *, bullet=False, conditional=False):
        low = s.lower().replace("’", "'")
        body = s.lstrip("- ").strip()
        exclusion = mode == "exclusion"
        if INFO.search(body) or (OBLIGATION.search(s) and not exclusion):
            return
        if exclusion and (not bullet or body[:1].islower() or body[:1] in "(["):
            return  # lowercase items continue a parent item that is already recorded
        extra = {"exclusion": True} if exclusion else {}
        preferred = mode == "selection" or bool(PREFERRED.search(low))
        mandatory = not preferred
        if preferred:
            extra = {**extra, "preference": True}
        if mode == "selection":
            if bullet and len(body) >= 6 and not body[:1].islower():
                self.add(s, "other", "evidence_review", "selection", s, mandatory=False,
                         conditions={**extra, "selection": True},
                         title="Selection criterion: " + body[:120])  # fmt: skip
            return
        if EXEMPTION.search(low) and not exclusion:
            # "waived for nationals of ..." describes an exemption, not a requirement for everyone.
            self.add(s, "other", "manual_review", "exemption", mandatory=bool(re.search(r"\d", s)),
                     confidence=0.5, conditions={**extra, "exemption": True},
                     title="Possible exemption: " + body[:120])  # fmt: skip
            return
        if conditional:
            # A rule that applies only in some cases is never applied to everyone.
            if self.residence(s, low, mandatory, extra) or self.degree_age(
                s, low, mandatory, extra
            ):
                return
            if LANGUAGE_PROOF.search(s) and re.search(r"english", low):
                # Proof of the language of instruction is required on every track; the condition
                # only decides which language. English is the track for an English-taught course.
                self.add(s, "language", "evidence_review", "language_proof", None,
                         mandatory=mandatory,
                         conditions={**extra, "applies_if": body.split(":", 1)[0][:100]},
                         title="Official proof of English proficiency (English-taught courses)")  # fmt: skip
                return
            if re.search(r"ielts|toefl|\b[abc][12]\b|language|gpa|grade|experience", low) and (
                APPLICANT_MODAL.search(s) or re.search(r"\d", s)
            ):
                self.add(s, "other", "manual_review", mandatory=False, confidence=0.5,
                         conditions={**extra, "conditional": True},
                         title="Applies only in some cases: " + body[:120])  # fmt: skip
            return
        long_bullet = bullet and len(body) >= 30
        requirementish = bool(
            APPLICANT_MODAL.search(s)
            or re.search(r"\d|\brequired\b|\bmandatory\b", s, re.I)
            or long_bullet
        )
        if (
            not exclusion
            and requirementish
            and (AMBIGUOUS.search(low) or self.heterogeneous_or(low))
        ):
            self.add(s, "other", "manual_review", mandatory=mandatory, confidence=0.5,
                     conditions=extra)  # fmt: skip
            return
        found = False
        for classifier in (
            self.language, self.gpa, self.experience, self.degree_age, self.residence,
            self.nationality, self.age,
        ):  # fmt: skip
            found = classifier(s, low, mandatory, extra) or found
        if not exclusion and not found:
            found = self.degree(s, low, mandatory, extra)
        elif (
            not exclusion
            and re.search(r"undergraduate (?:degree|studies)|bachelor|first degree", low)
            and not re.search(r"experience", low)
        ):
            found = self.degree(s, low, mandatory, extra) or found
        if self.graduation_date(s, low, mandatory, extra) or found:
            if re.search(
                r"research experience", low
            ):  # "a strong record (research experience ...)"
                self.research(s, low, mandatory, extra)
            return
        wants_document = (
            APPLICANT_MODAL.search(s)
            or re.search(
                r"\b(?:required|mandatory|needed|submit|upload|provide|include|copy of)\b", low
            )
            or (bullet and len(body) < 80)
        )
        if wants_document and self.documents(s, low, mandatory, extra):
            return
        if self.skills(s, low, mandatory, extra) or self.research(s, low, mandatory, extra):
            return
        if exclusion:
            self.add(s, "other", "manual_review", "exclusion", mandatory=True, confidence=0.5,
                     conditions={**extra, "declaration": True},
                     title="Not excluded: " + body[:140])  # fmt: skip
            return
        if mode != "requirements":
            return
        if re.search(r"experience|internship", low) and APPLICANT_MODAL.search(s):
            self.add(s, "experience", "evidence_review", "experience", s, mandatory=mandatory,
                     conditions=extra)  # fmt: skip
            return
        rule = re.match(r"(?:not|no|never|be|hold|have)\b", body, re.I) and len(body) >= 12
        if APPLICANT_MODAL.search(s) or (bullet and self.strong and (len(body) >= 30 or rule)):
            self.add(s, "other", "manual_review", mandatory=mandatory, confidence=0.5,
                     conditions={**extra, "declaration": bool(bullet and self.strong)})  # fmt: skip

    def graduation_date(self, s, low, mandatory, extra):
        date = re.search(r"(\d{4}-\d{2}-\d{2})", s)
        if "graduat" not in low or not date:
            return False
        if "after" in low:
            kind, operator = "date_after", ">=" if "on or after" in low else ">"
        elif re.search(r"before|\bby\b", low):
            kind, operator = "date_before", "<=" if re.search(r"on or before|\bby\b", low) else "<"
        else:
            self.add(s, "graduation", "manual_review", mandatory=mandatory, confidence=0.5,
                     conditions=extra)  # fmt: skip
            return True
        self.add(s, "graduation", kind, "graduation_date", date.group(1), operator=operator,
                 mandatory=mandatory, conditions=extra)  # fmt: skip
        return True

    def document_line(self, line, split=True):
        if split and len(line) > 400:
            # A flattened table: judge each cell on its own so that one cell's condition
            # ("only if you are awarded") does not leak into the others.
            for chunk in re.split(r"\s(?=- )|\ball applicants\b|(?<=[.;])\s+(?=[A-Z])", line):
                if len(chunk.strip()) >= 4:
                    self.document_line(chunk.strip(), split=False)
            return
        low = line.lower().replace("’", "'")
        body = line.lstrip("- ").strip()
        if (
            INFO.search(body)
            or OBLIGATION.search(line)
            and not re.search(r"letter|certificate", low)
        ):
            return
        if re.fullmatch(
            r"(?:optional|if applicable|recommended|additional)[^:]{0,40}:", body, re.I
        ):
            self.optional_block = True
            return
        if self.documents(line, low, True, {}):
            return
        if LANGUAGE_PROOF.search(line) or re.search(r"\bielts\b|\btoefl\b", low):
            self.language(line, low, not self.optional_block, {})

    def run(self):
        lines = self.text.splitlines()
        has_headings = any(heading_text(ln.strip()) for ln in lines)
        mode = "requirements" if not has_headings else "intro"
        if not has_headings and re.search(
            r"documents? (?:for|required|checklist)|application documents|required documents",
            self.text[:400],
            re.I,
        ):
            mode = "documents"
        conditional_block = False
        list_block = None
        skip = 0
        for index, raw in enumerate(lines):
            line = raw.strip()
            if skip:
                skip -= 1
                continue
            marker = re.fullmatch(r"\[\[page (\d+)\]\]", line)
            if marker:
                self.page = int(marker.group(1))
                continue
            source = re.fullmatch(r"\[\[source (\d+)[^\]]*\]\]", line)
            if source:
                self.source_index = int(source.group(1))
                mode, self.page = "intro", None
                continue
            title = heading_text(line)
            if title is not None and re.fullmatch(r"[\d.)\s]+", title):
                continue  # "## 1." numbers the parts of one section
            if title is not None:
                list_block = None
                mode = section_mode(title)
                self.section_index += 1
                self.strong = bool(STRONG_SECTION.search(title))
                self.optional_block = False
                conditional_block = False
                self.sections.append({"title": title[:120], "mode": mode})
                continue
            if len(line) < 4 or mode == "ignore":
                continue
            self.section_text[self.section_index] = (
                self.section_text.get(self.section_index, "") + "\n" + line
            )
            line = re.sub(r"^[–—•·]\s+", "- ", line) if line not in self.text else line
            bullet = line.startswith("- ")
            if not bullet:
                conditional_block = False
                list_block = None
                if line.endswith(":") and re.search(r"preferred|desirable|recommended", line, re.I):
                    list_block = "preferred"
                elif re.search(r"degrees? include:$", line, re.I):
                    list_block = "examples"
                elif re.search(
                    r"following (?:fields?|subjects?|disciplines?|areas?)[^:]{0,20}:$", line
                ):
                    # "... in one of the following fields:" and its items are one requirement.
                    items = []
                    for following in lines[index + 1 :]:
                        if not following.strip().startswith("- ") or len(following.strip()) > 80:
                            break
                        items.append(following)
                    whole = "\n".join([raw, *items]).strip()
                    if items and whole in self.text and mode in {"requirements", "other", "intro"}:
                        self.read(whole, "requirements")
                        skip = len(items)
                        continue
            elif list_block == "examples":
                continue
            elif list_block == "preferred":
                for s in sentences(line):
                    self.add(s, "other", "manual_review", mandatory=False, confidence=0.5,
                             conditions={"preference": True, "conditional": True},
                             title="Preferred: " + s.lstrip("- ")[:120])  # fmt: skip
                continue
            if re.fullmatch(r"(?:- )?(?:IELTS|TOEFL)[^\d\n]{0,80}", line):
                # The test name on one line and its scores on the next ones.
                items = []
                for following in lines[index + 1 : index + 4]:
                    short = following.strip()
                    if not re.search(r"\d", short) or len(short) > 80 or OTHER_TEST.search(short):
                        break
                    if re.search(r"IELTS|TOEFL", short):
                        break
                    items.append(following)
                whole = "\n".join([raw, *items]).strip()
                if items and whole in self.text:
                    self.read(whole, "requirements")
                    skip = len(items)
                    continue
            if bullet and OTHER_TEST.search(line) and not re.search(r"IELTS|TOEFL", line, re.I):
                continue  # one more accepted certificate, not a separate requirement
            line_conditional = bool(CONDITIONAL.search(line)) or conditional_block
            if line.endswith(":") and CONDITIONAL.search(line):
                conditional_block = True
            if mode == "documents":
                self.document_line(line)
                continue
            if mode in {"intro", "other"}:
                # Outside requirement sections only explicit, measurable requirements count.
                low = line.lower()
                if not (
                    re.search(r"ielts|toefl|\bgpa\b", low)
                    and re.search(r"\d", low)
                    or re.search(
                        r"(?:you|applicants?|candidates?) must|to be eligible|"
                        r"(?:applicants?|candidates?) (?:should|need to|have to|are required to) "
                        r"(?:hold|have|be|possess|demonstrate|prove)|"
                        r"open to (?:students|applicants|candidates|graduates)|graduates in ",
                        low,
                    )
                ):
                    continue
                for s in sentences(line):
                    self.read(s, "requirements", conditional=line_conditional)
                continue
            for s in sentences(line):
                if s.startswith("- ") or not bullet:
                    self.read(s, mode, bullet=bullet, conditional=line_conditional)
                else:
                    self.read(s, mode, bullet=False, conditional=line_conditional)
        self.merge_language_alternatives()
        self.note_other_tests()
        self.drop_redundant_language_proof()
        return self.criteria

    def drop_redundant_language_proof(self):
        """'Prove sufficient English' or 'English at B2' next to 'IELTS 6.5 or TOEFL 95' is one
        requirement: the thresholds already demand an official test result."""
        thresholds = {
            (c.conditions.get("source_index"), c.mandatory)
            for c in self.criteria
            if c.key in {"toefl", "ielts"}
            or (
                c.criterion_type == "any_of"
                and any(x.key in {"toefl", "ielts"} for x in c.children)
            )
        }
        self.criteria = [
            c
            for c in self.criteria
            if not (
                c.key in {"language_proof", "language_level:english", "language_ability:english"}
                and (c.conditions.get("source_index"), c.mandatory) in thresholds
            )
        ]

    def note_other_tests(self):
        """A page that also accepts Cambridge, PTE or a new TOEFL scale gives applicants another
        way to prove their English, so one low score never decides the requirement alone."""
        for i, c in enumerate(self.criteria):
            keys = {c.key} | {child.key for child in c.children}
            section = c.conditions.get("section")
            text = self.section_text.get(section, "")
            if not keys & {"toefl", "ielts"}:
                continue
            missing = {"toefl", "ielts"} - keys
            if OTHER_TEST.search(text) or any(re.search(name, text, re.I) for name in missing):
                self.criteria[i] = c.model_copy(
                    update={"conditions": {**c.conditions, "other_tests": True}}
                )

    def merge_language_alternatives(self):
        """IELTS and TOEFL thresholds given in one section are alternatives, not both required."""
        by_section = {}
        for c in self.criteria:
            if c.key in {"toefl", "ielts"} and c.criterion_type.startswith("numeric"):
                by_section.setdefault((c.conditions.get("section"), c.mandatory), []).append(c)
        for (_, mandatory), group in by_section.items():
            if len({c.key for c in group}) < 2:
                continue
            first = self.criteria.index(group[0])
            stated = {}  # a page often repeats its minimum scores; each one is one alternative
            for c in group:
                stated.setdefault((c.key, c.criterion_type, c.required_value, c.operator), c)
                if c.conditions.get("section_minimum"):
                    stated[(c.key, c.criterion_type, c.required_value, c.operator)] = c
            repeated, group = group, list(stated.values())
            children = [
                c.model_copy(
                    update={
                        "conditions": {"section_minimum": True}
                        if c.conditions.get("section_minimum")
                        else {}
                    }
                )
                for c in group
            ]
            merged = Criterion(
                source_text=group[0].source_text,
                source_page=group[0].source_page,
                title=" or ".join(c.title for c in group),
                description=" ".join(dict.fromkeys(c.source_text for c in repeated)),
                category="language",
                criterion_type="any_of",
                mandatory=mandatory,
                children=children,
                conditions={k: v for k, v in group[0].conditions.items()},
            )
            self.criteria = [c for c in self.criteria if c not in repeated]
            self.criteria.insert(min(first, len(self.criteria)), merged)


def classify_page(text, title, criteria):
    low = (title + "\n" + text).lower()

    def score(pattern):
        return len(re.findall(pattern, low))

    scholarship = score(
        r"scholarships?|stipend|fellowship|bursar|grant\b|fully funded|monthly (?:payment|allowance)|"
        r"tuition waiver|stipendium|funding"
    )
    programme = score(r"programme|program\b|curriculum|\bects\b|semester|modules?|master of")
    organisation = score(
        r"who we are|our mission|founded in|registered association|our members|headquarter|"
        r"annual report|our work|we stand for|member universities|our organi[sz]ation"
    )
    eligibility = [c for c in criteria if c.category != "documents" and c.mandatory]
    if organisation >= 2 and not eligibility:
        return "organization"
    if not eligibility:
        return "scholarship_overview" if scholarship >= 3 else "general"
    if scholarship >= 3:
        return "scholarship_requirements"
    if programme >= 3:
        return "degree_programme_requirements"
    return "requirements"


PAGE_MESSAGES = {
    "organization": (
        "This page describes an organisation. It does not state eligibility requirements for a "
        "specific scholarship."
    ),
    "scholarship_overview": (
        "This page describes a scholarship but does not list its eligibility requirements."
    ),
    "general": "No eligibility requirements were found in this source.",
}


def extract_source(text, *, title=""):
    """Return criteria plus a report describing the page and what was found."""
    extractor = Extractor(text)
    criteria = extractor.run()
    page_type = classify_page(text, title, criteria)
    eligibility = [c for c in criteria if c.mandatory and c.category != "documents"]
    if not eligibility:
        status = "insufficient" if not criteria else "partial"
        message = PAGE_MESSAGES.get(page_type, PAGE_MESSAGES["general"])
        if criteria:
            message = "Only application documents were found; no eligibility requirements."
        message += (
            " Add the programme's official eligibility page or PDF guide as another source, or "
            "paste the official requirements."
        )
    else:
        status, message = "ok", ""
    return {
        "criteria": criteria,
        "report": {
            "status": status,
            "message": message,
            "page_type": page_type,
            "sections": extractor.sections[:80],
            "requirement_count": len(eligibility),
            "document_count": len([c for c in criteria if c.category == "documents"]),
            "preference_count": len([c for c in criteria if not c.mandatory]),
        },
    }


def extract_requirements(text):
    return extract_source(text)["criteria"]
