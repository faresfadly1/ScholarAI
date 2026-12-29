"""What is the student asking? Language, programme, degree level, cycle and topics, by rules."""

from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date

from app.discovery.countries import BY_NAME
from app.discovery.records import fold as _fold

LANGS = ("en", "ar", "tr")
ARABIC = re.compile(r"[\u0600-\u06ff]")
TURKISH_LETTERS = re.compile(r"[ğışĞİŞ]")
TURKISH_WORDS = re.compile(
    r"\b(ne|nedir|kac|icin|hangi|hangileri|burs\w*|nasil|nerede\w*|zaman|misin|miyim|midir|var mi|"
    r"bana|bir|ver|bu|mi|mu|ve|ile|yuksek lisans|basvur\w*|karsiliyor|gerekli)\b"
)


def fold(text: str) -> str:
    """Accent-free lower case; Arabic letters are reduced to one spelling as well."""
    text = _fold((text or "").replace("İ", "i"))
    return text.replace("ة", "ه").replace("ى", "ي").replace("ـ", "").replace("’", "'")


def detect_language(question: str) -> str:
    letters = [c for c in question if c.isalpha()]
    if letters and sum(bool(ARABIC.match(c)) for c in letters) / len(letters) > 0.3:
        return "ar"
    if TURKISH_LETTERS.search(question) or len(TURKISH_WORDS.findall(fold(question))) >= 2:
        return "tr"
    return "en"


LEVELS = {
    "doctoral": r"\bph\.? ?d\b|\bdoctora\w*|\bdphil\b|\bdoktora\w*|دكتورا",
    "master": r"\bmasters?\b|\bmaster's\b|\bm\.?sc\b|\bma\b|\byuksek lisans\w*|ماجستير|ماستر",
    "bachelor": r"\bbachelor'?s?\b|\bundergrad\w*|\bb\.?sc\b|(?<!yuksek )\blisans\b|بكالوريوس",
    "research": r"\bresearch program\w*|arastirma programi|برنامج بحثي",
}


# A degree the student already has: "with a bachelor's degree" is a question about the next level.
_BACHELOR = r"(?:bachelor'?s?|undergraduate|b\.?sc|بكالوريوس)"
_MASTER = r"(?:master'?s?|m\.?sc|ماجستير)"
_HAVE = (
    r"(?:\b(?:with|have|has|hold|holding|got|finished|completed|after)(?: (?:a|an|my|only|just|the))*"
    r"|(?:معي|لدي|عندي|معاي|حاصل على|حاصله على|بعد|انهيت|بشهاده)(?: (?:شهاده|درجه))?) ?(?:ال)?"
)
_NOT_A_COURSE = r"(?! ?(?:'s)? ?(?:scholarship|program|course|option|level|stud|call|track|منح))"
HELD = {
    "bachelor": rf"{_HAVE}{_BACHELOR}(?: degree)?{_NOT_A_COURSE}(?!\w)|(?<!yuksek )\blisans (?:mezun|diploma|derece)",
    "master": rf"{_HAVE}{_MASTER}(?: degree)?{_NOT_A_COURSE}(?!\w)|\byuksek lisans (?:mezun|diploma|derece)",
}
NEXT_LEVEL = {"bachelor": "master", "master": "doctoral"}


def detect_levels(folded: str) -> list[str]:
    held = [level for level, pattern in HELD.items() if re.search(pattern, folded)]
    asked = re.sub("|".join(HELD[x] for x in held), " ", folded) if held else folded
    levels = [level for level, pattern in LEVELS.items() if re.search(pattern, asked)]
    return levels or ([NEXT_LEVEL[held[-1]]] if held else [])


# Checked in this order; the answer follows the same order.
TOPICS = {
    "deadline": r"\bdeadline|due date|last (day|date)|\bclos(e|es|ing)\b|until when|\bwhen (is|are|does|do|will|can|should|was)\b|^when\b|"
    r"\b(is|are|still)\b.*\bopen\b|son basvuru|ne zaman|\bacik mi\b|اخر موعد|موعد|متي|مفتوح",
    "stipend": r"\bstipends?\b|allowance|salary|per month|monthly|how much|\bmaas|\baylik|\bayda\b|"
    r"ne kadar|راتب|شهري|سنوي|مبلغ|كم (تدفع|يدفع|تعطي)",
    "tuition": r"tuition|(?<!application )(?<!processing )\bfees?\b|ogrenim ucret|\bharc\b|رسوم",
    "housing": r"accommodation|dorm|housing|\brent\b|konaklama|barinma|\byurt\b|سكن",
    "insurance": r"insurance|sigorta|تامين",
    "travel": r"\bflights?\b|airfare|\bplane\b|\btickets?\b|\bucak|\bbilet|طيران|تذكره|تذاكر",
    "gpa": r"\bc?gpa\b|\bgrades?\b|average|ortalama|معدل",
    "age": r"\bage\b|\bhow old\b|too old|\byoung|\byas\b|\byasi|عمر|\bالسن\b",
    "language": r"ielts|toefl|topik|\benglish\b|language|\bdil\b|\bdili\b|ingilizce|korece|"
    r"اللغه|لغه|ايلتس|توفل",
    "nationality": r"nationalit|citizen|passport holder|uyruk|vatandas|جنسي|مواطن",
    "nomination": r"nominat|sending partner|aday goster|ترشيح",
    "documents": r"\bdocuments?\b|paperwork|certificates?|letters?\b|transcript|\bbelge|\bevrak|"
    r"mektu[bp]|مستند|وثيق|وثايق|اوراق|خطاب",
    "apply": r"(how|where)\b.*\bapply|application (portal|link|page)|(nasil|nereden) basvur|"
    r"(كيف|اين|وين)\b.*(قدم|تقديم|تقدم)|رابط",
    "funding": r"\bcovers?\b|benefits?|what .*(pay|include)|funding\b|kapsi|karsil|imkan|"
    r"تغطي|تمويل|مزايا|living (cost|expense)s?|fully[- ]funded|tam burslu",
    "training": r"language (class|course|training|lesson)|dil (kursu|egitimi)|(دوره|دورات|دراسه) اللغه",
    "eligibility": r"eligib|qualif|requirement|who can apply|can i apply|conditions|\bsartlar|"
    r"\bsarti|kosul|uygun mu|kimler|شروط|موهل|يحق|متطلبات",
    "missing": r"\bmissing\b|\beksik|ناقص|ينقص",
}
CHANCES = re.compile(
    r"\bchances?\b|probab|likelihood|how likely|guarantee|\bpromise\b|تضمن|\bodds\b|"
    r"\bwill i\b.*\b(get|win|be|receive)\b|\bpredict|\bsansim|kazanma sans|kabul (edilir|alir) miyim|"
    r"kesin.*kazan|garanti|فرصتي|فرص (القبول|قبول)|احتمال|ضمان|مضمون|يتم قبولي|ساقبل|هل ساحصل"
)
SEARCH = re.compile(
    r"\bscholarships\b|\bfellowships\b|\b(find|search|show|list|recommend|suggest|any)\b.*\b(scholarship|funding|grant)|"
    r"\bburslar|\bburs(u|lari)? (var|bul|oner|ara)|hangi burs|(oner|listele|goster)\w*\b.*burs|"
    r"burs\w*.*(hangileri|oner|listele|var mi)|المنح\b|منح\b|\bمنحا\b|ابحث|اقترح|رشح لي|"
    r"\b(any|which|what)\b.*\bfully[- ]funded"
)
SCHOLARSHIP_WORDS = re.compile(
    r"scholarship|fellowship|grant|funding|studentship|\bburs|منح|appl(y|ication)|basvur|تقديم|"
    r"universit|\buni\b|جامع|study|degree|eligib"
)
PROFILE_WORDS = re.compile(
    r"\bmy (profile|cv|documents?|application)\b|\b(am|do|can|would) i\b|\bfor me\b|\bsuit me\b|"
    r"profil|\bben(im)?\b|\bbana\b|\bmiyim\b|ملفي|سيرتي|\bلي\b|هل انا|هل يمكنني"
)
#: "Is it open to Syrians?", "does it accept Turkish students?"
ACCEPTS = re.compile(
    r"\b(open|available) (to|for) (\w+(ns|is|ese|ish|ians?)\b|students from|people from|citizens)|"
    r"\baccepts? \w+ (students|applicants|citizens)"
)
RESULTS = re.compile(
    r"\bresults?\b.*\b(out|announced?|published|released)|announce\w* .*results?|sonuclar\w*|نتايج|النتيجه"
)
#: Holding or applying for several at once: a rule of each scholarship, not a search.
SEVERAL = re.compile(
    r"\b(two|both|several|multiple|more than one)\b.*(at (the same time|once)|together|simultaneous)|"
    r"\b(apply|applying) (to|for) (two|several|multiple|more than one)\b|combine|"
    r"ayni anda|birden fazla burs|في نفس الوقت|اكثر من منح"
)
#: A personal condition that the list cannot filter by.
PERSONAL = re.compile(
    r"\bgpa\b|ortalama|معدل|\bi am from\b|\bi'?m from\b|\bfor \w+(ian|ish|ese|ani|cans?|ptians?|i) "
    r"(students?|citizens?|nationals?|applicants?)\b|vatandas|ogrencileri icin|للطلاب ال|للمصريين"
)
FULL = re.compile(r"fully[- ]funded|full scholarship|tam burs|ممول\w* بالكامل|كامل\w* التمويل")
OPEN = re.compile(r"\bopen\b|right now|currently|available now|\bacik|su an|مفتوح|الان|حاليا")

# Named programmes with structured records. ``strong`` names the programme itself; ``country`` only
# points to it when the student is asking about one scholarship, not looking for several.
FAMILIES = {
    "gks": {
        "strong": r"\bgks\b|\bgks-[gu]\b|\bkgsp\b|global korea|\bniied\b",
        "country": r"\bkorean?\b|\bkore\b|\bguney kore|كوري",
    },
    "sh-dissertation": {"strong": r"dissertation scholarship", "country": ""},
    "sh": {
        "strong": r"stipendium|hungaricum|\bsh\b|tempus|ستيبنديوم|هنغاريكوم|هنجاريكوم",
        "country": r"\bhungar\w*|\bmacar\w*|المجر|هنغاري|مجري",
    },
}
ALIASES = {  # other scripts and spellings → words that appear in the record names
    "تشيفنينج": "chevening", "شيفنينج": "chevening", "تشيفنينغ": "chevening", "ايفل": "eiffel", "eyfel": "eiffel",
    "المنح التركيه": "turkiye burslari", "المنحه التركيه": "turkiye burslari",
    "turkey scholarships": "turkiye burslari", "turkish government scholarship": "turkiye burslari",
    "turkiye burs": "turkiye burslari", "رودس": "rhodes", "كومنولث": "commonwealth",
    "politecnico di milano": "polimi", "padova": "padua", "japanese government": "mext",
}  # fmt: skip
GENERIC = set(
    """scholarship scholarships fellowship fellowships programme programmes program programs
    international excellence master masters master's phd doctoral doctorate study studies students
    student for of the and in at a an to all academic disciplines fee paying university universities
    prize part time award awards merit based global government postgraduate graduate undergraduate
    research high potential embassy recommendation applications window one tier bachelor's bachelor
    european joint applied advanced science sciences engineering management technology technologies
    health sustainable systems materials medicine nursing mathematical mathematics analysis modelling
    geometry physics optics imaging computational data artificial intelligence environmental energy
    water food public policy economics culture cultural world bank national republic institute
    professionals related courses development selection school schools foundation lab laboratory
    scholars degree degrees country countries state states empower fct studentships business digital
    innovation innovative new law social arts music media education language languages history
    security economy marine nuclear smart transition ecosystem design architecture chemistry biology
    biomedical clinical molecular human rights migration sport sports tourism wood forest forestry
    agriculture animal plant plants quantum space cyber cybersecurity robotics software big think
    first year two full funded partial open young talent leaders leadership society urban rural
    climate change disaster risk burslari bursu burs""".split()
)
#: Words that start a sentence with a capital without being a name.
NOT_NAMES = set(
    """what which when where who why how are is does do can could will would should tell show list
    give the this that my your any all best new next last open find help burs bursun hangi""".split()
)
STOP_COUNTRY_WORDS = {w for name in BY_NAME for w in fold(name).split()} | {
    "swiss", "swedish", "irish", "german", "french", "dutch", "italian", "japan", "japanese",
    "ireland", "toronto", "paris", "london",
}  # fmt: skip

COUNTRY_WORDS = {
    "KR": r"korea|\bkore\b|كوريا", "HU": r"hungary|macaristan|المجر|هنغاريا",
    "DE": r"germany|german\b|almanya|المانيا", "FR": r"france|french\b|fransa|فرنسا",
    "NL": r"netherlands|holland|dutch\b|hollanda|هولندا", "GB": r"\buk\b|united kingdom|england|britain|ingiltere|بريطانيا|انجلترا",
    "IE": r"ireland|irlanda|ايرلندا", "SE": r"sweden|swedish\b|isvec|السويد",
    "CH": r"switzerland|swiss\b|isvicre|سويسرا", "IT": r"italy|italian\b|italya|ايطاليا",
    "ES": r"spain|spanish\b|ispanya|اسبانيا", "PT": r"portugal|portekiz|البرتغال",
    "TR": r"\bturkey\b|turkiye|turkish\b|تركيا", "JP": r"japan|japonya|اليابان",
    "CN": r"china|chinese\b|\bcin\b|\bcin'|الصين", "CA": r"canada|kanada|كندا",
    "FI": r"finland|finlandiya|فنلندا", "SK": r"slovakia|slovakya|سلوفاكيا",
    "PL": r"poland|polonya|بولندا", "CZ": r"czech|cekya|التشيك", "AT": r"austria\b|avusturya|النمسا",
    "BE": r"belgium|belcika|بلجيكا", "DK": r"denmark|danimarka|الدنمارك", "NO": r"norway|norvec|النرويج",
    "GR": r"greece|yunanistan|اليونان", "HK": r"hong kong|هونغ كونغ",
}  # fmt: skip
FIELD_WORDS = {
    "computing": r"computer|\bai\b|artificial intelligence|data science|software|cyber|bilgisayar|yapay zeka|حاسوب|حاسبات|ذكاء اصطناعي|برمج",
    "engineering": r"engineer|muhendis|هندس", "business": r"business|econom|management|finance|\bmba\b|isletme|ekonomi|اقتصاد|اداره اعمال",
    "health": r"medic|health|nurs|pharma|\btip\b|saglik|طب\b|الطب|صحه|تمريض", "law": r"\blaw\b|hukuk|قانون",
    "education": r"\bteaching\b|pedagog|egitim bilim|تربيه", "environment": r"environment|climate|cevre|iklim|بييه|مناخ",
    "social": r"politic|social science|sociolog|siyaset|sosyal bilim|سياس|اجتماع", "maths": r"\bmath|statistic|matematik|رياضيات|احصاء",
    "physics_chemistry": r"physics|chemistry|fizik|kimya|فيزياء|كيمياء", "life_sciences": r"biolog|life science|biyoloji|احياء|بيولوج",
    "arts": r"\barts?\b|music|sanat|فنون", "humanities": r"humanities|history|linguist|tarih bolum|تاريخ|ادب",
    "architecture": r"architect|mimarlik|عماره|معماري", "agriculture": r"agricult|food science|tarim|زراع",
}  # fmt: skip
MONTHS = [
    ("january", "ocak", "يناير"), ("february", "subat", "فبراير"), ("march", "mart", "مارس"),
    ("april", "nisan", "ابريل"), ("may", "mayis", "مايو"), ("june", "haziran", "يونيو"),
    ("july", "temmuz", "يوليو"), ("august", "agustos", "اغسطس"), ("september", "eylul", "سبتمبر"),
    ("october", "ekim", "اكتوبر"), ("november", "kasim", "نوفمبر"), ("december", "aralik", "ديسمبر"),
]  # fmt: skip
NAMED = re.compile(
    r"((?:[A-Z][\w'&-]+\s+){1,6})(?:Scholarships?|Fellowships?|Programmes?|Programs?|Grants?|Awards?|Prize)\b"
)
#: "Fulbright deadline", "the Fulbright bursu": one or more capitalised words before a topic word.
NAMED_LOOSE = re.compile(
    r"\b((?:[A-Z][\w&-]{2,}\s+){1,4})(?:scholarship|fellowship|grant|award|deadline|requirements|bursu)",
)


@dataclass
class Query:
    question: str
    lang: str
    folded: str
    levels: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    families: list[str] = field(default_factory=list)
    slugs: list[str] = field(default_factory=list)  # discovery records named in the question
    countries: list[str] = field(default_factory=list)
    fields: list[str] = field(default_factory=list)
    year: int | None = None
    period: tuple[date, date] | None = None
    chances: bool = False
    search: bool = False
    full: bool = False
    open: bool = False
    about_me: bool = False
    personal: bool = False
    unknown_name: str | None = None
    related: bool = False

    @property
    def level(self) -> str | None:
        return self.levels[0] if len(self.levels) == 1 else None


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^\w']+", fold(text)) if t]


def name_keys(record: dict) -> set[str]:
    """Words that identify this record on their own, such as "radboud" or "chevening"."""
    own = {t for t in _tokens(record["name"]) if len(t) >= 3 and not t.isdigit()}
    return own - GENERIC - STOP_COUNTRY_WORDS


def match_records(folded: str, records: list[dict]) -> list[str]:
    for alias, words in ALIASES.items():
        if alias in folded:
            folded += " " + words
    asked = set(_tokens(folded))
    best: list[tuple[float, str]] = []
    for r in records:
        name = {t for t in _tokens(r["name"]) if len(t) >= 3} - {"the", "and", "for"}
        hit = name & asked
        if not hit:
            continue
        coverage = len(hit) / len(name)
        keys = name_keys(r)
        curated = r["source_key"] != "erasmus_mundus"
        if (curated and keys & asked) or (coverage >= 0.6 and len(hit) >= 2 and hit - GENERIC):
            best.append((len(keys & asked) + coverage, r["slug"]))
    if not best:
        return []
    top = max(score for score, _ in best)
    return [slug for score, slug in sorted(best, reverse=True) if score >= top - 0.35][:3]


def _period(folded: str, today: date) -> tuple[date, date] | None:
    for number, names in enumerate(MONTHS, 1):
        for name in names:
            found = re.search(rf"\b{name}\w{{0,4}}(?:\s+(20\d\d))?", folded)
            if found and not (name in ("may", "mart") and not found[1]):
                year = int(found[1]) if found[1] else today.year + (number < today.month)
                return date(year, number, 1), date(year, number, monthrange(year, number)[1])
    return None


def understand(question: str, records: list[dict], today: date | None = None) -> Query:
    today = today or date.today()
    f = fold(question)
    q = Query(question=question, lang=detect_language(question), folded=f)
    q.levels = detect_levels(f)
    q.topics = [t for t, pattern in TOPICS.items() if re.search(pattern, f)]
    if ACCEPTS.search(f):
        q.topics = [t for t in q.topics if t not in ("deadline", "eligibility")] + ["nationality"]
        q.topics = list(dict.fromkeys(q.topics))
    if "training" in q.topics:
        q.topics = [t for t in q.topics if t not in ("language", "funding", "tuition")]
    if RESULTS.search(f):
        q.topics = [t for t in q.topics if t != "deadline"]
    q.chances = bool(CHANCES.search(f))
    several = bool(SEVERAL.search(f))
    q.search = bool(SEARCH.search(f)) and not several
    q.personal = bool(PERSONAL.search(f))
    q.full, q.open = bool(FULL.search(f)), bool(OPEN.search(f))
    q.about_me = bool(PROFILE_WORDS.search(f))
    q.related = bool(SCHOLARSHIP_WORDS.search(f) or q.topics)
    q.countries = [c for c, pattern in COUNTRY_WORDS.items() if re.search(pattern, f)]
    if re.search(r"sending partner", f) and q.countries:
        q.topics = [t for t in q.topics if t != "nomination"] + ["nationality"]
    q.fields = [name for name, pattern in FIELD_WORDS.items() if re.search(pattern, f)]
    q.period = _period(f, today)
    years = [int(y) for y in re.findall(r"\b(20[2-3]\d)\b", f)]
    q.year = years[0] if years else None
    strong = [k for k, p in FAMILIES.items() if re.search(p["strong"], f)]
    q.families = strong
    q.slugs = match_records(f, records)
    if not strong and not q.slugs and not q.search:
        q.families = [k for k, p in FAMILIES.items() if p["country"] and re.search(p["country"], f)]
    if "sh-dissertation" in q.families:
        q.families = ["sh-dissertation"]
    if not q.families and not q.slugs:
        named = NAMED.search(question)
        if named:
            q.unknown_name = named[0].strip()
        elif (loose := NAMED_LOOSE.search(question)) and not q.countries and not q.search:
            words = [w for w in loose[1].split() if fold(w) not in GENERIC | NOT_NAMES]
            q.unknown_name = " ".join(words) or None
    return q
