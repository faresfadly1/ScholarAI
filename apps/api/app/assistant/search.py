"""Find the sentences of an official call that answer a detailed question.

Hybrid retrieval, one level finer than the RAG pipeline: BM25 over sentences and dense search over
the stored pgvector chunks are fused, then the same cross-encoder scores the best few sentences.
Reading a dozen sentences instead of a dozen 300-token chunks is what makes this quick enough for a
small server, and the reader gets the sentence itself instead of a page of text.
"""

from __future__ import annotations

import math
import re
import threading
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import select

from app.assistant import vectors
from app.assistant.understand import fold
from app.core.config import settings
from app.models.knowledge import KbDocument, KbPage

CANDIDATES = 8  # sentences read by the cross-encoder
#: Calibrated on development questions only (eval/assistant_upgrade/dev_cases.py).
FUSION = 20  # reciprocal rank fusion of words, sentence meaning and chunk meaning
CROSS = 0.3  # weight of the cross-encoder next to the fused rank
THRESHOLD = 0.5
MAX_CHARS = 380

BULLET = "●○➢•◈■※"
BREAK = re.compile(rf"(?<=[.!?;])\s+(?=[A-Z(“\"0-9{BULLET}-])|\s+(?=[{BULLET}])|\s+(?=\* [A-Z])")
STOP = set(
    """a an and any are as at be by can could do does for from get has have how i if in is it its many
    may me much must my need of on or our should so than that the their them then there they this to
    was we what when where which who why will with would you your scholarship scholarships programme
    program happens tell please know someone people""".split()
)
#: Words students use → words the official calls use.
SYNONYMS = {
    "phd": "doctoral", "master": "master's", "masters": "master's",
    "spouse": "family members accompanying dependents", "wife": "family members accompanying",
    "husband": "family members accompanying", "children": "family members accompanying",
    "kids": "family members accompanying", "family": "accompanying members",
    "flat": "accommodation rental", "rent": "accommodation rental", "dorm": "dormitory accommodation",
    "quit": "withdraw withdrawal terminate", "leave": "withdraw absence", "refund": "return repay",
    "pay back": "return repay full amount", "job": "work employment part-time", "work": "employment part-time",
    "email": "contact e-mail address", "contact": "inquiries e-mail phone", "questions": "contact inquiries e-mail",
    "extend": "extension extended duration", "longer": "extension extended",
    "length": "duration period maximum months", "long": "duration period years",
    "years": "duration period", "fail": "failing exam unsuccessful", "fails": "failing exam unsuccessful",
    "result": "announcement results final", "results": "announcement final successful",
    "winners": "successful candidates awarded", "awarded": "successful candidates number",
    "change": "transfer modify", "switch": "transfer change", "post": "hard copy mail submit",
    "paper": "hard copies", "size": "maximum file mb", "upload": "uploaded file documents",
    "again": "re-apply previously awarded", "reapply": "re-apply previously awarded",
    "postpone": "postponement deferral", "defer": "postponement", "taught": "teach classes",
    "give up": "renounce withdraw", "refuse": "renounce withdraw", "flight": "airfare ticket travel expenses",
    "plane": "airfare ticket travel expenses", "lives": "residing", "living in": "residing",
    "biggest": "maximum size", "largest": "maximum size", "printed": "hard copies", "print": "hard copies",
    "enough": "cover costs contribution", "live on": "living costs contribution",
    "tell me": "inform informed notify", "notify": "inform informed", "announced": "informed results",
    "chooses": "selection nomination decision", "decides": "selection nomination decision",
    "priority": "given priority", "bonus": "additional points", "extra points": "additional points",
    "notarized": "notary public notarized", "papers": "documents", "salary": "wage employment",
    "off campus": "live on campus dormitory", "cancel": "cancellation terminated",
    "returned": "returned submitted documents", "visa": "visa residence permit",
}  # fmt: skip
PLAIN_WORDS = {
    "(my )?(wife|husband|spouse|children|kids)": "family members", "quit": "withdraw",
    "phd": "doctoral", "flat|apartment": "accommodation", "pay back": "return the money",
}  # fmt: skip
#: Turkish and Arabic words for details, so the English calls can be searched.
GLOSSARY = {
    r"\baile|\bes(im|i)\b|cocuk|عايل|زوج|اطفال": "family members accompanying",
    r"\biade|استرداد|ارجاع|تعاد": "returned refund", r"uzat|تمديد|تجديد": "extension extended duration",
    r"\bsinav|امتحان|اختبار": "exam", r"\bders|حصص|دروس": "classes teach",
    r"\bcalis(mak|abilir|ma izni)|العمل|وظيف": "work employment part-time",
    r"kac (universite|program)|كم (جامعه|برنامج)|عدد الجامعات": "how many universities programmes apply",
    r"\bsure(si)?\b|kac (yil|ay)|مده|كم (سنه|شهر)": "duration period years months",
    r"\biletisim|e-?posta|تواصل|ايميل|بريد": "contact e-mail inquiries",
    r"\bapostil|تصديق|موثق": "apostille notarized", r"\btavsiye|توصيه": "recommendation letter",
    r"\bmotivasyon|دافع": "motivation letter", r"\bvize|تاشير|فيزا": "visa residence permit",
    r"\bbirak|ayril|انسحاب|اترك": "withdraw withdrawal return amount", r"\bsaglik|صحي|طبي": "medical health",
    r"\bdanisman|مشرف": "supervisor", r"\bertele|تاجيل": "postponement",
    r"\bdosya|ملفات|حجم": "file maximum mb upload", r"\bsonuc|نتايج|نتيجه": "results final announcement",
    r"\byurt(ta|lar)?\b|سكن جامعي": "dormitory live on campus", r"ek puan|نقاط اضافيه": "additional points",
    r"(degistir|degis).*universite|universite.*degis|تغيير الجامعه|(تغيير|تحويل).*جامع": "change transfer university",
    r"\bucak|\bbilet|تذكره|طيران": "airfare flight ticket", r"yasayan|مقيم|يقيم": "residing",
    r"\bkez|tekrar|مره اخري|مجددا": "re-apply previously awarded",
}  # fmt: skip


CONTACT = re.compile(
    r"\be-?mail|\bcontact\b|\bphone\b|\b(send|ask|have) .*\bquestions?\b|\biletisim|e-?posta|تواصل|ايميل|البريد"
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def stem(word: str) -> str:
    for ending in (
        "ations",
        "ation",
        "ements",
        "ement",
        "ings",
        "ing",
        "ies",
        "ions",
        "ion",
        "ed",
        "es",
        "s",
    ):
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[: -len(ending)]
    return word


def terms(text: str) -> list[str]:
    return [stem(w) for w in re.findall(r"[a-z]{2,}|\d[\d,.]*\d|\d", fold(text)) if w not in STOP]


@dataclass
class Sentence:
    page: int
    text: str
    heading: str
    before: str = ""  # end of the sentence before, so "the course" or "it" has a meaning
    counts: Counter = field(repr=False, default_factory=Counter)

    @property
    def meaning(self) -> str:
        """The sentence with what it refers to, as the encoders read it."""
        return f"{self.heading or self.before} {self.text}".strip()[:600]


@dataclass
class Index:
    document: dict
    sentences: list[Sentence]
    df: Counter
    average: float


_indexes: dict[str, tuple[str, Index]] = {}
_lock = threading.Lock()


def _english(s: Sentence) -> Sentence:
    """The Korean call repeats every answer in Korean; one language is enough to search and show."""
    text = re.split(r"\s*(?:문|답)\. ?", s.text)[0]
    hangul = len(re.findall(r"[가-힣]", text))
    s.text = "" if hangul > 0.3 * len(text) else text
    return s


def _split(page: int, text: str) -> list[Sentence]:
    flat = re.sub(rf"([{BULLET}])\s*\n\s*", r"\1 ", text)
    flat = re.sub(r"\[N\d+\]", " ", re.sub(r"\s+", " ", flat))
    out, held, heading = [], "", ""
    for part in BREAK.split(flat):
        part = part.strip()
        if not part.strip(BULLET + " -*"):
            continue
        if part[0] in "◈■" and len(part) < 90:
            heading = part.strip(BULLET + " ")
        if part[0] in "◈■" and len(held) > 25:  # a new item of the call, not more of the last one
            out.append(Sentence(page, held.strip(BULLET + " -"), heading))
            held = ""
        held = f"{held} {part}".strip()
        if len(held) >= 70:
            out.append(Sentence(page, held.strip(BULLET + " -"), heading))
            held = ""
    if held:
        out.append(Sentence(page, held.strip(BULLET + " -"), heading))
    pieces = []
    for s in out:  # tables have no sentence ends: read them in overlapping windows
        if len(s.text) <= MAX_CHARS * 1.6:
            pieces.append(s)
            continue
        start = 0
        while start < len(s.text) - 60:
            window = s.text[start : start + MAX_CHARS]
            if start:
                window = window.split(" ", 1)[-1]
            pieces.append(Sentence(page, window.rsplit(" ", 1)[0], s.heading))
            start += MAX_CHARS - 90
    pieces = [s for s in map(_english, pieces) if len(s.text) > 25]
    for i, s in enumerate(pieces):  # a question alone answers nothing: keep its answer with it
        if s.text.startswith("Q. ") or s.text.endswith("?"):
            for answer in pieces[i + 1 : i + 4]:
                if answer.text.startswith("Q. ") or len(s.text) + len(answer.text) > MAX_CHARS:
                    break
                s.text += " " + answer.text
    for previous, s in zip([None, *pieces], pieces):
        if previous:
            s.before = previous.text[-170:].split(" ", 1)[-1]
        s.counts = Counter(terms(f"{s.heading} {s.text}"))
    return pieces


def index_of(db, key: str) -> Index | None:
    """The sentences of one current document. Built once and kept until the document changes."""
    doc = db.scalar(
        select(KbDocument).where(KbDocument.source_key == key, KbDocument.is_current.is_(True))
    )
    if not doc:
        return None
    stamp = f"{doc.id}:{doc.sha256 if hasattr(doc, 'sha256') else doc.retrieved_at}"
    with _lock:
        if key in _indexes and _indexes[key][0] == stamp:
            return _indexes[key][1]
    rows = db.execute(
        select(KbPage.page, KbPage.text)
        .where(KbPage.document_id == doc.id, KbPage.is_meaningful.is_(True))
        .order_by(KbPage.page)
    ).all()
    sentences = [s for page, text in rows for s in _split(page, text)]
    if not sentences:
        return None
    built = Index(
        document={
            "source_key": key, "title": doc.title, "url": doc.source_url, "cycle": doc.version_label,
            "paginated": bool((doc.meta or {}).get("paginated", True)),
            "checked": doc.retrieved_at.isoformat() if doc.retrieved_at else None,
        },
        sentences=sentences,
        df=Counter(t for s in sentences for t in s.counts),
        average=sum(sum(s.counts.values()) for s in sentences) / len(sentences),
    )  # fmt: skip
    with _lock:
        _indexes[key] = (stamp, built)
    return built


def _source(index: Index, page: int, quote: str, score: float) -> dict:
    document = index.document
    return {
        "score": score,
        "key": f"document:{document['source_key']}",
        "title": document["title"],
        "quote": quote,
        "url": document["url"] + (f"#page={page}" if ".pdf" in document["url"].lower() else ""),
        "page": page if document["paginated"] else None,
        "cycle": document["cycle"],
        "level": None,
        "checked": document["checked"],
    }


def contact(db, keys: list[str]) -> list[dict]:
    """The address an official call names most often is the one of its own office."""
    for key in keys:
        index = index_of(db, key)
        found = [(e.lower().rstrip("."), s) for s in (index.sentences if index else [])
                 for e in EMAIL.findall(s.text)]  # fmt: skip
        if not found:
            continue
        address, count = Counter(e for e, _ in found).most_common(1)[0]
        if count > 1 or len({e for e, _ in found}) == 1:
            sentence = next(s for e, s in found if e == address)
            at = sentence.text.lower().index(address)
            quote = sentence.text[max(0, at - 160) : at + len(address) + 60]
            return [_source(index, sentence.page, quote.strip(), 1.0)]
    return []


DOCUMENTS = {
    "form": r"application form", "photo": r"recent photo", "motivation": r"motivation letter",
    "personal": r"personal statement", "plan": r"study plan|research plan|work plan",
    "recommendation": r"letters? of recommendation|recommendation letter",
    "language": r"proof of language proficiency|English Proficiency Test",
    "degree": r"graduation certificate|degree certificate|school certificates|certificates and their translations",
    "transcript": r"transcript", "supervisor": r"statement by the supervisor|statement of supervisor",
    "justification": r"letter of justification", "citizenship": r"proof of citizenship",
    "agreement": r"applicant agreement", "consent": r"consent to collect", "statement": r"statement for application",
    "medical": r"medical (assessment|certificate)",
    "passport": r"applicant.s passport|passport.s data page|copy of identification",
}  # fmt: skip
SECTION = re.compile(
    r"Basic Application Documents All|DOCUMENTS TO SUBMIT|submit the following documents", re.I
)
SECTION_END = re.compile(r"Additional Documents for|Documentation Requirements|^\d\.\d\.\d?\.? ")


def document_list(db, keys: list[str]) -> tuple[list[tuple[str, bool]], dict] | None:
    """[(document, optional)] named in the document section of the call, with the source."""
    for key in keys:
        index = index_of(db, key)
        sentences = index.sentences if index else []
        start = next(
            (i for i, s in enumerate(sentences) if SECTION.search(s.text) and "...." not in s.text),
            None,
        )
        if start is None:
            continue
        section = [sentences[start]]
        for s in sentences[start + 1 : start + 40]:
            if SECTION_END.search(s.text):
                break
            section.append(s)
        text = " ".join(s.text for s in section)
        found = []
        for name, pattern in DOCUMENTS.items():
            if m := re.search(pattern, text, re.I):
                mark = re.search(r"\b(Req|Opt|Required|Optional)\b", text[m.end() : m.end() + 70])
                found.append((m.start(), name, bool(mark) and mark[1].startswith("Opt")))
        if len(found) < 2 and "following documents" in section[0].text:
            return [], _source(index, section[0].page, section[0].text[: MAX_CHARS * 2], 1.0)
        if len(found) >= 2:
            quote = (section[0].text if len(section[0].text) > 80 else text)[:MAX_CHARS]
            source = _source(index, section[0].page, quote.rsplit(" ", 1)[0] + " …", 1.0)
            return [(name, optional) for _, name, optional in sorted(found)], source
    return None


SPELLINGS = {
    "Türkiye": r"T(u|ü|u¨)rk(iye|ey)", "Viet": r"Viet ?[Nn]am", "Iran": r"Iran\b", "Laos": r"Lao",
    "Moldova": r"Moldova", "Bosnia and Herzegovina": r"Bosnia",
}  # fmt: skip


def sentence_with(db, keys: list[str], pattern: str) -> dict | None:
    """The first sentence of the call that matches the pattern, as a source."""
    for key in keys:
        index = index_of(db, key)
        for s in index.sentences if index else []:
            if re.search(pattern, s.text, re.I):
                return _source(index, s.page, s.text, 1.0)
    return None


def country_line(db, keys: list[str], country: str) -> dict | None:
    """The part of a country list in the call that names this country."""
    spelling = SPELLINGS.get(country, re.escape(country))
    wanted = re.compile(rf"(?<!South )\b{spelling}")
    for key in keys:
        index = index_of(db, key)
        for s in index.sentences if index else []:
            found = wanted.search(s.text)
            names = len(re.findall(r"\b[A-Z][a-z]{3,}", s.text))
            if found and names >= 8 and "Embassy" not in s.text and "Universit" not in s.text:
                start = s.text.rfind(",", 0, max(0, found.start() - 60)) + 1
                quote = s.text[start or max(0, found.start() - 60) : found.end() + 60]
                quote = quote.split(" ", 1)[-1].rsplit(" ", 1)[0].strip(" ,")
                return _source(index, s.page, quote, 1.0)
    return None


def _bm25(index: Index, weights: dict[str, float], k1=1.4, b=0.6) -> list[float]:
    n = len(index.sentences)
    idf = {t: math.log(1 + (n - index.df[t] + 0.5) / (index.df[t] + 0.5)) for t in weights}
    scores = []
    for s in index.sentences:
        size = k1 * (1 - b + b * sum(s.counts.values()) / index.average)
        scores.append(
            sum(w * idf[t] * s.counts[t] * (k1 + 1) / (s.counts[t] + size)
                for t, w in weights.items() if s.counts[t])
        )  # fmt: skip
    return scores


def english_query(folded: str, lang: str, topic_words: str = "") -> str:
    """The question in the words of the English calls."""
    if lang == "en":
        extra = " ".join(v for k, v in SYNONYMS.items() if re.search(rf"\b{k}\b", folded))
        return f"{folded} {extra}".strip()
    found = " ".join(v for pattern, v in GLOSSARY.items() if re.search(pattern, folded))
    return f"{found} {topic_words}".strip()


def _dense_pages(db, query: str, keys: list[str]) -> list[tuple[str, int]]:
    from app.genai.retrieval import Filters, dense_search

    found = dense_search(
        db, query, settings.kb_default_strategy, settings.kb_embedding_model, 8,
        Filters(source_keys=keys, current_only=True),
    )  # fmt: skip
    pages = [(c.source_key, p) for c in found for p in range(c.page_start, c.page_end + 1)]
    return list(dict.fromkeys(pages))


def search(db, question: str, query: str, keys: list[str], limit: int = 5) -> list[dict]:
    """Ranked sentences. ``question`` is what the cross-encoder reads, ``query`` is for retrieval."""
    from app.genai.rerank import get_reranker

    indexes = [i for i in (index_of(db, k) for k in keys) if i]
    if not indexes or not query.strip():
        return []
    for word, meaning in PLAIN_WORDS.items():  # the calls never say "wife" or "flat"
        question = re.sub(rf"\b{word}\b", meaning, question)
    own = set(terms(question))
    query = f"{query} {question}"
    weights = {t: 1.0 if t in own else 0.45 for t in terms(query)}
    pool = []
    for index in indexes:
        for sentence, score in zip(index.sentences, _bm25(index, weights), strict=True):
            pool.append([score, index, sentence])
    pool.sort(key=lambda x: -x[0])
    ranks: dict[int, list[float]] = {}
    found = {id(s): (index, s) for _, index, s in pool}
    for rank, (score, _, sentence) in enumerate(pool[:60]):
        if score > 0:
            ranks.setdefault(id(sentence), []).append(1 / (FUSION + rank))
    meaning = vectors.similarity([s.meaning for _, _, s in pool], question)
    close = sorted(
        ((m, id(s)) for m, (_, _, s) in zip(meaning, pool, strict=True) if m is not None),
        reverse=True,
    )
    near = {place: m for m, place in close}
    for rank, (_, place) in enumerate(close[:60]):
        ranks.setdefault(place, []).append(1 / (FUSION + rank))
    pages = {page: rank for rank, page in enumerate(_dense_pages(db, question, keys))}
    for place in list(ranks):
        index, sentence = found[place]
        page = pages.get((index.document["source_key"], sentence.page))
        if page is not None:
            ranks[place].append(0.5 / (FUSION + page))
    order = sorted(ranks, key=lambda x: -sum(ranks[x]))[:CANDIDATES]
    chosen = [found[place] for place in order]
    if not chosen:
        return []
    texts = [s.meaning for _, s in chosen]
    logits = get_reranker(None).score(question, texts)
    # Fused ranks order best; the cross-encoder is best at telling whether there is an answer at all.
    # Measured on eval/assistant_upgrade/dev_search.py: right sentence in the first two 33/50 by
    # fused ranks, 27/50 by the cross-encoder.
    top = sum(ranks[order[0]])
    ranked = []
    for place, logit, found_there in zip(order, logits, chosen, strict=True):
        probability = 1 / (1 + math.exp(-logit))
        ranked.append(
            (
                probability,
                sum(ranks[place]) / top + CROSS * probability,
                near.get(place),
                found_there,
            )
        )
    ranked.sort(key=lambda x: -x[1])
    out, seen = [], set()
    for probability, _, close_to, (index, s) in ranked:
        same = re.sub(r"\W+", "", s.text.lower())[:120]
        if any(same in other for other in seen):  # also the answer of a question already shown
            continue
        seen.add(re.sub(r"\W+", "", s.text.lower()))
        quote = s.text if len(s.text) <= MAX_CHARS else s.text[:MAX_CHARS].rsplit(" ", 1)[0] + " …"
        source = _source(index, s.page, quote, round(probability, 4))
        out.append({**source, "similarity": round(close_to or 0, 3)})
    return out[:limit]
