"""What is the student asking? Language, programme, degree level, cycle and topics, by rules."""

from __future__ import annotations

import difflib
import re
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache

from app.assistant.student import DEMONYMS
from app.discovery.countries import BY_NAME, COUNTRIES
from app.discovery.records import fold as _fold

LANGS = ("en", "ar", "tr")
ARABIC = re.compile(r"[\u0600-\u06ff]")
TURKISH_LETTERS = re.compile(r"[ğışĞİŞ]")
TURKISH_WORDS = re.compile(
    r"\b(ne|nedir|kac|icin|hangi|hangileri|burs\w*|nasil|nerede\w*|zaman|misin|miyim|midir|var mi|"
    r"bana|bir|ver|bu|mi|mu|ve|ile|yuksek lisans|basvur\w*|karsiliyor|gerek\w*|uygun|m[iu]y[iu]m|belge\w*|sart\w*|kaps\w*|ulke\w*|son)\b"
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
    r"\b(is|are|still)\b.*\bopen\b|\bstill accept|\bannounced\b|\bextended\b.*\bdeadline|son basvuru|ne zaman|\bacik mi\b|اخر موعد|موعد|متي|مفتوح",
    "stipend": r"\bstipends?\b|allowance|salary|per month|monthly|how much|\bmaas(i|in|lar\w*)?\b|\baylik|\bayda\b|"
    r"ne kadar|راتب|شهري|سنوي|مبلغ|كم (تدفع|يدفع|تعطي)",
    "tuition": r"tuition|(?<!application )(?<!processing )\bfees?\b|ogrenim ucret|\bharc\b|رسوم",
    "housing": r"accommodation|dorm|housing|\brent\b|konaklama|barinma|\byurt\b|سكن",
    "insurance": r"insurance|sigorta|تامين",
    "travel": r"\bflights?\b|airfare|\bplane\b|\btickets?\b|\bucak|\bbilet|طيران|تذكره|تذاكر",
    "gpa": r"\bc?gpa\b|\bgrades?\b|average|ortalama|معدل",
    "age": r"\bage\b|\bhow old\b|too old|\byoung|years old|\bapplicants?\b.*\b(up to|over|under|above) \d\d\b|\byas\b|\byasi|عمر|\bالسن\b",
    "language": r"ielts|toefl|topik|\bspeakers?\b|\bspeak\b|\benglish\b|language|\bdil\b|\bdili\b|ingilizce|korece|"
    r"اللغه|لغه|ايلتس|توفل",
    "nationality": r"nationalit|citizen|passport holder|uyruk|vatandas|جنسي|مواطن",
    "nomination": r"nominat|sending partner|aday goster|ترشيح",
    "documents": r"\bdocuments?\b|paperwork|\bpapers\b|certificates?|letters?\b|transcript|\bbelge|\bevrak|"
    r"mektu[bp]|مستند|وثيق|وثايق|اوراق|خطاب",
    "apply": r"\b(how (do|can|to|does|should|would|will)|where)\b.*\bapply|application (portal|link|page)|(nasil|nereden) basvur|"
    r"(كيف|اين|وين)\b.*(قدم|تقديم|تقدم)|رابط|\bweb ?site\b|\blink\b|\burl\b|web sitesi",
    "funding": r"\bcovers?\b|benefits?|what .*(pay|include)|funding\b|kapsi|karsil|imkan|"
    r"تغطي|تمويل|مزايا|\bpays?\b|\bworth\b|\bbenefit|fully[- ]funded|tam burslu",
    "living": r"living (cost|expense)s?|\bliving\b.*\b(cover|pay)|yasam (gider|masraf)|(تكاليف|نفقات) المعيش",
    "duration": r"how long|\bduration\b|how many (years|months|semesters)|\bkac (yil|ay)\b|ne kadar sur|كم (سنه|سنوات|شهر)|\bمده\b",
    "training": r"language (class|course|training|lesson)|dil (kursu|egitimi)|(دوره|دورات|دراسه) اللغه",
    "eligibility": r"eligib|qualif|requirement|\bwhat (do|would|will) (i|we|you) need\b|\bwhat is needed\b|who (can|may) apply|who can (get|have|receive|take|win)|(who|whom) is (it|this|that) (open|for)|open to whom|can i apply|conditions|\bsartlar|"
    r"\bsarti|kosul|uygun mu|kimler|شروط|موهل|يحق|متطلبات",
    "experience": r"(work|working|professional|job|research) experience|years of experience|is (deneyimi|tecrubesi)|خبره",
    "family": r"\bspouses?\b|\bwife\b|\bhusband\b|\bchild(ren)?\b|\bkids?\b|\bfamily\b|\bfamilies\b|\bdependan?ts?\b|"
    r"\besim\b|\baile|\bcocuk|زوج|اطفال|عايل",
    "supervisor": r"\bsupervisors?\b|danisman|مشرف",
    "degree": r"degree (class|classification|result)|\bhono(u)?rs\b|with only (a|my) (bachelor|master)|"
    r"(only|just) (have|hold) (a|my) (bachelor|master)",
    "missing": r"\bmissing\b|\beksik|ناقص|ينقص",
}
CHANCES = re.compile(
    r"\bchances?\b|probab|likelihood|how likely|guarantee|\bpromise\b|تضمن|\bodds\b|"
    r"\bi (will|would)( definitely| surely)? (win|get in|be (accepted|selected))|\b(certain|sure) (that )?i\b|"
    r"\bwill i\b.*\b(get|win|be|receive)\b|\bpredict|\bsansim|kazanma sans|kabul (edilir|alir) miyim|"
    r"\b(percentage|percent|rate)\b.*\b(like me|my)\b|\b(like me|me)\b.*\bwin\b|kesin.*kabul|"
    r"kesin.*kazan|garanti|\bihtimalim|olasiligim|(نسبه|فرصه|احتمال\w*) (قبولي|نجاحي|فوزي)|فرصتي|فرص (القبول|قبول)|احتمال|ضمان|مضمون|يتم قبولي|ساقبل|هل ساحصل"
)
SEARCH = re.compile(
    r"\bscholarships\b|\bfellowships\b|\b(find|search|show|list|recommend|suggest|any)\b.*\b(scholarship|funding|grant)|"
    r"\bburslar|\bburs(u|lari)? (var|bul|oner|ara)|hangi burs|(oner|listele|goster)\w*\b.*burs|"
    r"burs\w*.*(hangileri|oner|listele|var mi)|المنح\b|منح\b|\bمنحا\b|ابحث|اقترح|رشح لي|"
    r"\b(any|which|what)\b.*\bfully[- ]funded"
)
COMPARE = re.compile(
    r"\bcompar|\bversus\b|\bvs\b|\bdifferen(t|ce)|\bwhich (one|of|is|has|pays|closes|can|call)\b|\bbetter\b|"
    r"\b(before|after|more than|earlier|higher|first|more|or)\b|karsilastir|\bfark|hangisi|قارن|مقارن|الفرق|ايهما|افضل"
)
CONTINUES = re.compile(
    r"^\W*(and|also|what about|how about|peki|ya|و|ماذا عن|وماذا عن)\b|\b(it|that|this|they|them|those|these|"
    r"there|its|their)\b|\bbunu\w*|\bonu\w*|\bbunlar|\bpeki\b|^و(ماذا|كم|متي|هل|ما)|\bذلك\b|\bهذا\b"
)
SCHOLARSHIP_WORDS = re.compile(
    r"scholarship|fellowship|grant|funding|studentship|\bburs|منح|appl(y|ication)|basvur|تقديم|"
    r"universit|\buni\b|جامع|study|degree|eligib"
)
PROFILE_WORDS = re.compile(
    r"\bmy (profile|cv|documents?|application)\b|\b(am|do|can|would) i\b|\bfor me\b|\bsuit me\b|"
    r"profil|\bben(im)?\b|\bbana\b|\bm[iu]y[iu]m\b|ملفي|سيرتي|\bلي\b|هل انا|هل يمكنني"
)
#: "Is it open to Syrians?", "does it accept Turkish students?"
#: "Can Egyptians apply?", "I'm Nigerian, is it open to me?": only with a country next to it.
ALLOWED = re.compile(
    r"\bapply|\bapplicants?\b|\beligible|\bopen (to|for)|\bavailable|\baccept|\bget\b|\ballowed|"
    r"\bdo i (need|have) to be|basvur|\buygun|\balabilir|تقديم|تقدم|مؤهل|يحق|يستطيع|يمكن"
)
ACCEPTS = re.compile(
    r"\w+ (ogrenci|vatandas)\w* .*basvur|"
    r"\bcan (an? )?\w+(ns?|is?|ese|ish) (students? |citizens? )?apply|(هل يمكن|يحق) لل\w+ التقديم|"
    r"\b(open|available) (to|for) (?!applications|submissions|registrations)(\w+(ns|is|ese|ish|ians?)\b|students from|people from|citizens)|"
    r"\baccepts? \w+ (students|applicants|citizens)"
)
#: Statistics are not rules: "how many people apply from Egypt?" is no nationality question.
STATS = re.compile(
    r"how many\b.*\b(went to|were (given|awarded)|got (it|in|accepted)|won|applied|last year)\b|"
    r"how many (people|students|applicants|applications|candidates|egyptians?|turks|winners)\b|"
    r"(acceptance|success|selection) rate|kac kisi|كم (شخص|طالب|متقدم)|نسبه القبول"
)
ABOUT = {
    "levels": r"(what|which) (degree|study) (level|programme)|(what|which) levels?\b|"
    r"^\W*(is|are)\b.*\bfor (an? )?(phd|doctoral|master|bachelor|undergraduate)|hangi (derece|duzey)|اي (درجه|مرحله)",
    "provider": r"\b(who|which (university|organi[sz]ation|country|government|institution)) (offers|funds|runs|gives|provides|pays|organi[sz]es)|\bprovider\b|kim veriyor|من (يقدم|يمول)",
    "country": r"(which|what) countr(y|ies)(?!.*\b(apply|eligib|citizen|national|accept|allowed|open to))|^\W*where is\b|hangi ulke(?!.*(basvur|vatandas))|(اي|اين) (بلد|دوله)",
}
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
    "polimi": "politecnico milano", "بوليتكنيكو": "politecnico milano", "padova": "padua", "japanese government": "mext",
    "jjwbgsp": "world bank", "غيتس": "gates cambridge", "جيتس": "gates cambridge", "بريستول": "bristol", "bristol": "think big",
    "هانوفر": "hannover", "سيسا": "sissa", "أوناسيس": "onassis", "اوناسيس": "onassis", "توينتي": "twente",
    "بيرسون": "pearson", "داد ": "daad", "الداد": "daad", "ساكلاي": "paris-saclay", "ايساد": "esade",
    "هونغ كونغ": "hong kong", "هونج كونج": "hong kong", "ايرلندا": "ireland", "سلوفاكيا": "slovak",
    "لايدن": "leiden", "ليدن": "leiden", "رادبود": "radboud", "رادباود": "radboud",
    "ماستريخت": "maastricht", "هلسنكي": "helsinki", "لوند": "lund", "تشالمرز": "chalmers",
    "بادوفا": "padua", "وارويك": "warwick", "ميكست": "mext", "الحكومه اليابانيه": "mext",
    "الحكومه السويسريه": "swiss government", "البنك الدولي": "world bank",
    "المعهد السويدي": "swedish institute", "شوارزمان": "schwarzman", "فيزغراد": "visegrad",
    "isvec enstitusu": "swedish institute", "dunya bankasi": "world bank",
    "isvicre hukumeti": "swiss government", "japon hukumeti": "mext", 
}  # fmt: skip
GENERIC = set(
    """erasmus mundus joint course scholarship scholarships fellowship fellowships programme programmes program programs
    international excellence master masters master's phd doctoral doctorate study studies students
    student for of the and in at a an to all academic disciplines fee paying university universities
    prize part time award awards merit based global government postgraduate graduate undergraduate
    research high potential embassy recommendation applications window one tier bachelor's bachelor
    european applied advanced science sciences engineering management technology technologies
    health sustainable systems materials medicine nursing mathematical mathematics analysis modelling
    geometry physics optics imaging computational data artificial intelligence environmental energy
    water food public policy economics culture cultural world national republic institute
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

#: "a scholarship from Harvard", "IELTS for Clarendon?": a name no record contains.
PLAIN_CAPITALS = re.compile(
    r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|ph\.?d|bsc|msc|mba|ielts|toefl|topik|gpa|english|"
    r"europe|asia|africa|america|middle|east|west|north|south|arab|muslim|women|engineer|citizen|refugee",
    re.I,
)
NAMED_AFTER = re.compile(
    r"\b(?:from|at|by|for|of|about)\s+(?:the\s+)?((?:[A-Z][\w&'-]{3,}\s*){1,4})"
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
    cycle: int | None = None  # first year of an academic year such as 2028/29
    period: tuple[date, date] | None = None
    chances: bool = False
    search: bool = False
    full: bool = False
    open: bool = False
    about_me: bool = False
    personal: bool = False
    unknown_name: str | None = None
    compare: bool = False
    citizens: list[str] = field(default_factory=list)
    stats: bool = False
    about: list[str] = field(default_factory=list)  # plain facts: levels, provider, country
    continues: bool = False
    related: bool = False

    @property
    def level(self) -> str | None:
        return self.levels[0] if len(self.levels) == 1 else None

    @property
    def citizen(self) -> str | None:
        return self.citizens[0] if self.citizens else None


#: Words that never single out one scholarship, not even in a pair.
COMMON = set(
    """scholarship scholarships fellowship fellowships programme programmes program master masters
    master's phd doctoral bachelor degree degrees international students student study studies fee
    paying excellence full time part postgraduate graduate undergraduate courses and in at a an to
    research government university national fully funded""".split()
)


#: Home countries of applicants, as the English calls write them.
CITIZEN_NAMES = COUNTRIES | {
    "EG": "Egypt", "PK": "Pakistan", "MA": "Morocco", "SD": "Sudan", "JO": "Jordan", "TN": "Tunisia",
    "UA": "Ukraine", "SY": "Syria", "IQ": "Iraq", "IR": "Iran", "IN": "India", "ID": "Indonesia",
    "NG": "Nigeria", "KE": "Kenya", "GH": "Ghana", "ET": "Ethiopia", "BD": "Bangladesh",
    "VN": "Viet", "KZ": "Kazakhstan", "UZ": "Uzbekistan", "AZ": "Azerbaijan", "GE": "Georgia",
    "PS": "Palestin", "LB": "Leban", "DZ": "Algeria", "LY": "Libya", "YE": "Yemen",
    "AF": "Afghanistan", "NP": "Nepal", "CN": "China", "TR": "Türkiye", "SA": "Saudi Arabia",
    "SO": "Somalia",
}  # fmt: skip
CITIZENS_AR_TR = {
    r"تركيا|اتراك|تركي|\bturk(iye|ler)?\b": "TR", r"مصر|misir": "EG", r"سوري|suriye": "SY",
    r"سودان|sudan": "SD", r"اردن|urdun": "JO", r"مغرب|\bfas(li|lilar)?\b": "MA", r"عراق|\birak": "IQ",
    r"فلسطين|filistin": "PS", r"يمن|yemen": "YE", r"ليبي|libya": "LY", r"جزائر|cezayir": "DZ",
    r"تونس|tunus": "TN", r"لبنان|lubnan": "LB", r"باكستان|pakistan": "PK", r"صومال|somali": "SO",
    r"سعودي|suudi": "SA", r"\bazer": "AZ",
}  # fmt: skip


EUROPEANS = {
    "french": "FR", "spanish": "ES", "italian": "IT", "dutch": "NL", "polish": "PL", "greek": "GR",
    "swedish": "SE", "irish": "IE", "austrian": "AT", "belgian": "BE", "danish": "DK", "finnish": "FI",
    "portuguese": "PT", "romanian": "RO", "bulgarian": "BG", "czech": "CZ", "norwegian": "NO",
    "swiss": "CH", "canadian": "CA", "australian": "AU",
}  # fmt: skip
#: "Swiss Government scholarship", "Korean language", "study in Germany" are not about the applicant.
NOT_CITIZEN = re.compile(
    r"\b(swiss|swedish|hungarian|french|dutch|korean?|turkish|chinese|japanese|british) "
    r"(government|institute|excellence|language|universit\w+|scholarships?|bursu|(state )?exam)|"
    r"\bin (the )?\w+|global korea|"
    r"\w+ (liras?|pounds?|francs?|won|dollars?|kron\w+|dinars?|riyals?|dirhams?|forints?|yen|rupees?|yuan)\b|"
    r"(ليره|جنيه|فرنك|وون|دينار|ريال|درهم|دولار)\w* \w+"
)
EU_WORDS = re.compile(
    r"\b(eu|eea|european)\b.{0,12}(citizen|national|student|applicant|passport)|avrupa birligi vatandas|"
    r"مواطن\w* الاتحاد الاوروبي"
)


def country_name(code: str) -> str:
    special = {"EU": "EU countries", "PS": "Palestine", "LB": "Lebanon", "VN": "Vietnam"}
    return special.get(code) or CITIZEN_NAMES.get(code, code)


def _without_names(folded: str, names: list[str]) -> str:
    """The question without the scholarship names in it: "France Excellence Eiffel" is no country."""
    for name in names:
        own = {w for w in re.findall(r"\w+", fold(name)) if len(w) > 2}
        linking = "|".join(map(re.escape, sorted(own)))
        run = rf"\b(?:{linking})(?:[\s'’-]+(?:(?:the|of|for|and|in|at)\s+)?(?:{linking}))+\b"
        folded = re.sub(run, " ", folded)
    return folded


KOREAN = re.compile(
    r"\bkorean?[- ]?(\w+[- ])?(citizen|national(ity|s)?\b|passport)|\bkorean-\w+|\w+-korean\b|"
    r"\b(i am|i'm|we are) (a |half[- ]|also )?(south )?korean\b(?! gov| schol)|\bboth korean\b"
)


def _citizens(folded: str) -> list[str]:
    """Every citizenship named. Two passports count twice: a rule may exclude either of them."""
    found, text = [], folded
    if KOREAN.search(folded):  # "Korean" alone usually means the scholarship
        found.append("KR")
        text = re.sub(r"\b(south )?korean?\b", " ", text)
    while (code := _citizen(text)) and code not in found and len(found) < 3:
        found.append(code)
        words = [w for w, c in (DEMONYMS | EUROPEANS).items() if c == code]
        words += [n for c, n in CITIZEN_NAMES.items() if c == code]
        words += [n for n, c in BY_NAME.items() if c == code]
        for word in words:
            text = re.sub(rf"\b{re.escape(fold(word))}(ns?|ans?|s)?\b", " ", text)
    return found


def _citizen(folded: str) -> str | None:
    """ "Turkish", "Sudanese", "from Egypt", "السودانيين" → the country code; "EU" for EU citizens."""
    text = NOT_CITIZEN.sub(" ", folded)
    if EU_WORDS.search(text):
        return "EU"
    for word, code in (DEMONYMS | EUROPEANS).items():
        if re.search(rf"\b{fold(word)}s?\b", text):
            return code
    for code, name in CITIZEN_NAMES.items():
        if len(name) > 3 and re.search(rf"\b{fold(name)}(ns?|ans?|s)?\b", text):
            return code
    for pattern, code in CITIZENS_AR_TR.items():
        if re.search(pattern, text):
            return code
    names = ((n, c) for n, c in BY_NAME.items() if len(n) > 4)
    return next((c for n, c in names if re.search(rf"\b{fold(n)}\b", text)), None)


def _foreign_name(text: str, records: list[dict]) -> str | None:
    """The words that are no place, field, month or word of a record; ``None`` when all are known."""
    known = (
        STOP_COUNTRY_WORDS
        | set(DEMONYMS)
        | _vocabulary(tuple(r["name"] + " " + (r.get("provider") or "") for r in records))
    )
    words = [w.strip(" '-") for w in text.split()]
    strange = [
        w for w in words
        if not {fold(w), fold(w).rstrip("s")} & known and not PLAIN_CAPITALS.match(w)
        and not any(re.search(p, fold(w)) for p in (*COUNTRY_WORDS.values(), *FIELD_WORDS.values()))
    ]  # fmt: skip
    return " ".join(strange) or None


@lru_cache(maxsize=2)
def _vocabulary(names: tuple[str, ...]) -> frozenset[str]:
    return frozenset(t for n in names for t in _tokens(n)) | GENERIC | NOT_NAMES | set(SPELLING)


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^\w']+", fold(text)) if t]


@lru_cache(maxsize=2048)
def _name_words(name: str) -> tuple[frozenset[str], frozenset[str]]:
    """(all words, words that identify the record on their own, such as "radboud")."""
    words = {t for t in _tokens(name) if len(t) >= 3}
    own = {t for t in words if not t.isdigit()} - GENERIC - STOP_COUNTRY_WORDS
    return frozenset(words - {"the", "and", "for"}), frozenset(own)


def name_keys(record: dict) -> frozenset[str]:
    return _name_words(record["name"])[1]


#: Words of scholarship questions that are often misspelt.
SPELLING = (
    "stipendium hungaricum scholarship deadline requirements requirement monthly stipend eligibility "
    "eligible nationality language documents accommodation insurance tuition application dissertation "
    "doctoral master's masters bachelor"
).split()


def correct_spelling(folded: str, records: list[dict]) -> str:
    """ "stipendum hungaricum" → "stipendium hungaricum". Only longer words, only close matches."""
    names = {
        k
        for r in records
        if r["source_key"] != "erasmus_mundus"
        for k in name_keys(r)
        if len(k) >= 6
    }
    known = names | set(SPELLING)
    out = folded
    for word in set(re.findall(r"[a-z]{6,}", folded)) - known - GENERIC:
        near = difflib.get_close_matches(word, known, n=1, cutoff=0.88)
        if near and not word.startswith(near[0]):  # a plural is no mistake
            out = re.sub(rf"\b{word}\b", near[0], out)
    return out


def _pairs(name: str) -> set[str]:
    words = _tokens(name)
    return {f"{a} {b}" for a, b in zip(words, words[1:]) if {a, b} - COMMON - {"of", "the", "for"}}


LINKING = set("the a an of in at for and all to b".split())
#: "PhD scholarship" and "master's students" name no scholarship, even if one record has the words.
LOOSE = set(
    """scholarship scholarships fellowship fellowships programme program school university student
    students study studies phd doctoral master master's bachelor's graduate postgraduate research
    international national global applications courses""".split()
)


@lru_cache(maxsize=4)
def _unique_pairs(names: tuple[tuple[str, str], ...]) -> dict[str, str]:
    """Two words in a row that belong to one record only: "swedish institute", "world bank"."""
    owners: dict[str, set[str]] = {}
    for slug, name in names:
        for pair in _pairs(name):
            owners.setdefault(pair, set()).add(slug)
    return {
        pair: next(iter(s))
        for pair, s in owners.items()
        if len(s) == 1 and not set(pair.split()) & LINKING and set(pair.split()) - LOOSE
    }


#: Words that say nothing about which scholarship is meant.
COMMON = set("programme programmes program scholarship scholarships fellowship fellowships".split())


EMJM_WORDS = set(
    "erasmus mundus joint master master's masters degree programme course plus".split()
)


def match_records(folded: str, records: list[dict], compare: bool = False) -> list[str]:
    """Records named in the question: every scholarship with a word of its own, best match each."""
    for alias, words in ALIASES.items():
        if alias in folded:
            folded += " " + words
    asked = set(_tokens(folded))
    asked |= {w[:-2] for w in asked if w.endswith("'s")}  # "Warwick's scholarship"
    best: list[tuple[float, str, frozenset]] = []
    hits: dict[str, frozenset] = {}
    for r in records:
        name, keys = _name_words(r["name"])
        hit = hits[r["slug"]] = name & asked
        if not hit:
            continue
        coverage = len(hit) / len(name)
        curated = r["source_key"] != "erasmus_mundus"
        # All-ordinary names such as "Quantum Technologies and Engineering" need most of their words.
        whole = coverage >= 0.8 and len(hit - EMJM_WORDS) >= 2
        if (curated and keys & asked) or (
            coverage >= 0.6 and len(hit) >= 2 and (hit - GENERIC or whole)
        ):
            best.append(
                (
                    len(keys & asked) + coverage,
                    r["slug"],
                    keys & asked if curated and keys & asked else hit,
                )
            )
    # "SISSA geometry": a record that matches only some of another one's words is not meant.
    own = {slug: hits[slug] - COMMON for _, slug, _ in best}
    best = [x for x in best if not any(own[x[1]] < other for other in own.values())]
    taken = {slug for _, slug, _ in best}
    curated = tuple((r["slug"], r["name"]) for r in records if r["source_key"] != "erasmus_mundus")
    for pair, slug in _unique_pairs(curated).items():
        if slug not in taken and re.search(rf"\b{re.escape(pair)}\b", folded):
            best.append((1.0, slug, frozenset(pair.split())))
            taken.add(slug)
    best.sort(key=lambda x: (-x[0], x[1]))
    chosen: list[str] = []
    covered: dict[str, float] = {}
    for score, slug, words in best:
        fresh = {w for w in words if w not in covered}
        tie = words and all(score >= covered.get(w, 0) - 0.35 for w in words)
        # "Compare the Commonwealth master's and Commonwealth Shared": both have a word of their own.
        other = compare and all(own.get(slug, words) - own.get(x, words) for x in chosen)
        if (fresh and (len(fresh) == len(words) or not chosen)) or (not fresh and (tie or other)):
            chosen.append(slug)
            for w in words:
                covered.setdefault(w, score)
    return chosen[:4]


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
    f = correct_spelling(fold(question), records)
    q = Query(question=question, lang=detect_language(question), folded=f)
    q.compare = bool(COMPARE.search(f))
    q.continues = bool(CONTINUES.search(f))
    q.levels = detect_levels(f)
    q.topics = [t for t, pattern in TOPICS.items() if re.search(pattern, f)]
    if ACCEPTS.search(f):
        q.topics = [t for t in q.topics if t not in ("deadline", "eligibility")] + ["nationality"]
        q.topics = list(dict.fromkeys(q.topics))
    q.stats = bool(STATS.search(f))
    if q.stats:
        q.topics = []
    q.about = [k for k, p in ABOUT.items() if re.search(p, f)]
    if "living" in q.topics:
        q.topics = [t for t in q.topics if t not in ("funding", "stipend")]
    if "duration" in q.topics:
        q.topics = [t for t in q.topics if t not in ("stipend", "funding")]
    if set(q.topics) & {"tuition", "housing", "insurance", "travel"} and not re.search(
        r"stipend|allowance|salary|monthly|per month|maas|aylik|راتب|شهري", f
    ):
        q.topics = [t for t in q.topics if t != "stipend"]  # "how much tuition ..."
    if set(q.topics) & {"tuition", "housing", "insurance", "travel", "stipend"}:
        q.topics = [t for t in q.topics if t != "funding" or re.search(r"\bcover|include", f)]
    if "training" in q.topics:
        q.topics = [t for t in q.topics if t not in ("language", "funding", "tuition")]
    if re.search(r"\bagain\b|re-?apply|\btekrar\b|مره اخري|مجددا", f):
        q.topics = [t for t in q.topics if t not in ("deadline", "apply")]  # a rule, not a date
    if RESULTS.search(f):
        q.topics = [t for t in q.topics if t != "deadline"]
    if not q.topics and re.search(
        r"\d ?(€|\$|£|eur|usd|gbp|chf|sek|huf|krw|jpy|won|dollar|pound|franc|forint|yen)|[€$£] ?\d",
        f,
    ):
        q.topics = ["funding"]  # "is Eiffel 1,500 euros a month?"
    if {"experience", "family", "supervisor"} & set(q.topics):
        drop = {"funding", "travel", "duration", "apply"}
        if "family" in q.topics or not re.search(r"stipend|per month|monthly|\bpays?\b", f):
            drop.add("stipend")  # "how much work experience", "money for my wife"
        q.topics = [t for t in q.topics if t not in drop]
    elif re.search(r"\bwhat (does|do|will)\b.*\bpays?\b", f) and q.topics:
        q.topics = list(
            dict.fromkeys(["stipend", *q.topics])
        )  # "what does it pay, and is rent included?"
    q.chances = bool(CHANCES.search(f))
    several = bool(SEVERAL.search(f))
    slugs = match_records(f, records, q.compare)
    people = _without_names(f, [r["name"] for r in records if r["slug"] in slugs])
    if "nationality" in q.topics:
        q.citizens = _citizens(people)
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
    if cycle := re.search(r"\b(20[2-3]\d) ?[/–-] ?(?:20)?[2-3]\d\b", f):
        q.cycle = int(cycle[1])
    strong = [k for k, p in FAMILIES.items() if re.search(p["strong"], f)]
    q.families = strong
    q.slugs = slugs
    if "nationality" not in q.topics and (citizens := _citizens(people)) and not q.stats:
        kept = [x for x in q.topics if x not in ("deadline", "eligibility", "apply")]
        named = (q.slugs or strong) and not q.compare
        if ALLOWED.search(f) or (named and not kept):  # "I hold a British passport. Is X possible?"
            q.topics, q.citizens = [*kept, "nationality"], citizens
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
        if not q.unknown_name and (after := NAMED_AFTER.search(question)):
            q.unknown_name = _foreign_name(after[1], records)
            if q.search and not re.match(r"from|at|by", after[0]):
                q.unknown_name = None
            q.search = q.search and not q.unknown_name
    return q
