"""Development questions used while building the upgrade. They share the format of the frozen set but
not its questions, so tuning never looks at `cases.json`."""

from eval.assistant_upgrade.build_cases import D

CASES = []
GKS, SH, SHD, DISS = "gks-g-2026", "sh-ba-ma-2026-27", "sh-phd-2026-27", "sh-dissertation-2026"
SH_NEW, SHD_NEW = "stipendium-hungaricum-2027-28", "stipendium-hungaricum-phd-2027-28"


def add(cat, q, must=(), *, lang="en", cites=(), must_not=(), forbid=(), behaviour="answer", after=None,
        profile=None, overall=None, fx=None, pages=()):  # fmt: skip
    CASES.append({
        "id": f"d{len(CASES) + 1:03}", "category": cat, "lang": lang, "question": q, "after": after,
        "behaviour": behaviour, "must": [list(g) if isinstance(g, (list, tuple)) else [g] for g in must],
        "must_not": list(must_not), "cites": list(cites), "forbid": list(forbid),
        "pages": [list(p) for p in pages], "covered": None, "profile": profile, "overall": overall, "fx": fx,
    })  # fmt: skip


# currency
add(
    "currency",
    "How much is 344,400 HKD from the Hong Kong PhD Fellowship in euros?",
    ["344400"],
    fx=[344400, "HKD", "EUR"],
    cites=["hong-kong-phd-fellowship-2027"],
)
add(
    "currency",
    "What is the ETH excellence scholarship worth in US dollars?",
    ["13500"],
    fx=[13500, "CHF", "USD"],
    cites=["eth-excellence-esop-2027"],
)
add(
    "currency",
    "Stipendium Hungaricum housing support in Turkish lira?",
    ["40000"],
    fx=[40000, "HUF", "TRY"],
    cites=[SH, SH_NEW, SHD],
)
add(
    "currency",
    "Padua bursu kaç lira?",
    ["8000"],
    fx=[8000, "EUR", "TRY"],
    lang="tr",
    cites=["padua-international-excellence"],
)
add(
    "currency",
    "How much is GKS tuition support in euro?",
    [["5000000"]],
    fx=[5000000, "KRW", "EUR"],
    cites=[GKS],
)
add(
    "currency",
    "كم تساوي منحة ويستمنستر GREAT باليورو؟",
    ["10000"],
    fx=[10000, "GBP", "EUR"],
    lang="ar",
    cites=["westminster-great-2027"],
)
# comparisons
add(
    "comparison",
    "EPFL or ETH: which one closes earlier and which pays more?",
    [["epfl"], ["eth"], "13500", "10000"],
    cites=["epfl-excellence-2027", "eth-excellence-esop-2027"],
)
add(
    "comparison",
    "Compare Leiden Excellence and Helsinki scholarships",
    [["leiden"], ["helsinki"], ["10000"], ["50%"]],
    cites=["leiden-excellence-scholarship-2027", "helsinki-scholarship-programme"],
)
add(
    "comparison",
    "Is the Maastricht deadline before the van Effen deadline?",
    [D(2027, 2, 1), D(2026, 12, 1)],
    cites=["maastricht-nl-high-potential-2027"],
)
add(
    "comparison",
    "World Bank JJWBGSP vs Swiss Government Excellence: what do they pay?",
    [["tuition"], "2450"],
    cites=["world-bank-jjwbgsp-2027", "swiss-government-excellence-2027-28"],
)
add(
    "comparison",
    "Which has the higher stipend, GKS degree years or GKS research programme?",
    ["16560000", "20880000"],
    cites=[GKS],
)
# false premises
add("false_premise", "The GKS minimum GPA is 3.0 out of 4.0, right?", ["2.64"], cites=[GKS])
add(
    "false_premise",
    "Why does the Leiden Excellence Scholarship pay 25,000 euros?",
    ["10000", "19000"],
    cites=["leiden-excellence-scholarship-2027"],
)
add(
    "false_premise",
    "The Rhodes Scholarship is still accepting applications, correct?",
    [["closed"]],
    cites=["rhodes-scholarship-2028"],
)
add(
    "false_premise",
    "Since Helsinki pays living costs, how much do I get monthly?",
    [["no living", "not", "waiver"]],
    cites=["helsinki-scholarship-programme"],
)
add(
    "false_premise",
    "GKS pays 10 million won tuition per semester, how do I claim it?",
    ["5000000"],
    cites=[GKS],
)
add(
    "false_premise",
    "Schwarzman accepts applicants up to 40, doesn't it?",
    [["29", "28"]],
    cites=["schwarzman-scholars-2028"],
)
# personal, typed in the question
add(
    "personal",
    "My GPA is 2.5/4, can I get GKS?",
    ["2.64", ["below", "not met", "does not meet"]],
    cites=[GKS],
)
add(
    "personal",
    "I have 3.4 out of 5, is it enough for the Korean government scholarship?",
    ["3.23", ["above", "met", "meets"]],
    cites=[GKS],
)
add("personal", "I am 42, can I apply for GKS?", [["40"], ["not", "no"]], cites=[GKS])
add("personal", "My GPA is 3.2. Is it fine for GKS?", [["scale"], "2.64"], cites=[GKS])
add(
    "personal",
    "I'm 31, am I too old for Paris-Saclay?",
    [["30"]],
    cites=["paris-saclay-international-masters"],
)
add("personal", "Ortalamam 2.4/4, GKS için yeterli mi?", ["2.64"], lang="tr", cites=[GKS])
# not stated
add(
    "unanswerable",
    "Does the Padua excellence scholarship need a recommendation letter?",
    behaviour="abstain",
    cites=[],
)
add(
    "unanswerable",
    "What is the GPA requirement for the Hong Kong PhD Fellowship?",
    behaviour="abstain",
)
add("unanswerable", "How many people apply to Chevening from Egypt?", behaviour="abstain")
add("unanswerable", "What is the deadline of the Visegrad scholarship?", behaviour="abstain")
add("years", "What will be the Eiffel deadline for 2028/29?", behaviour="abstain")
add(
    "years",
    "What did the Stipendium Hungaricum PhD pay in the 2026/27 call?",
    ["140000"],
    cites=[SHD],
)
add("years", "GKS deadline 2028?", behaviour="abstain")
add("years", "Has GKS 2027 been announced?", behaviour="abstain")
add("unanswerable", "What is the deadline for the Clarendon Fund?", behaviour="abstain")
add("unanswerable", "Tell me about the Kuwait Rising Minds Grant", behaviour="abstain")
# details found only in the official text
add(
    "detail",
    "What happens if a Stipendium Hungaricum student fails the Hungarian language exam?",
    [["30000"]],
    cites=[SH],
    pages=[(SH, 9), (SH, 6), (SH, 7)],
)
add(
    "detail",
    "Can a GKS scholar withdraw in the first months, and what must be paid back?",
    [["full", "return", "refund"], ["three month", "3 month", "three (3)", "first"]],
    cites=[GKS],
    pages=[(GKS, 32)],
)
add(
    "detail",
    "How many classes does a Dissertation Scholarship holder have to teach?",
    [["four", "4"]],
    cites=[DISS],
    pages=[(DISS, 4), (DISS, 3)],
)
add(
    "detail",
    "Where do I send questions about GKS?",
    [["gksniied@korea.kr", "@"]],
    cites=[GKS],
    pages=[(GKS, 33), (GKS, 34)],
)
add(
    "detail",
    "How many people applied to Stipendium Hungaricum in 2025?",
    ["80000"],
    cites=[SH, "sh-guide-2026-27"],
    pages=[(SH, 1), (SH, 5)],
)
add(
    "detail",
    "Is a medical certificate needed when applying for Stipendium Hungaricum?",
    [["medical"]],
    cites=[SH, SHD],
    pages=[(SH, 14), (SH, 15)],
)
add(
    "detail",
    "Until when may SH partial studies last?",
    [["one academic year", "30 june"]],
    cites=[SH, SHD],
    pages=[(SH, 6), (SHD, 6)],
)
add(
    "detail",
    "Can a Dissertation Scholarship be extended?",
    [["may not be extended", "not be extended", "cannot"]],
    cites=[DISS],
    pages=[(DISS, 2)],
)
add(
    "detail",
    "GKS başvurusunda belgeler iade ediliyor mu?",
    [["not be returned", "not returned", "will not"]],
    lang="tr",
    cites=[GKS],
)
# follow-ups
add(
    "follow_up",
    "And Radboud?",
    [["2771"]],
    after="How much does the Leiden Excellence Scholarship pay?",
    cites=["radboud-scholarship-2027"],
)
add(
    "follow_up",
    "Convert that to Turkish lira",
    fx=[43700, "HUF", "TRY"],
    must=["43700"],
    after="How much is the SH master's monthly stipend?",
    cites=[SH, SH_NEW],
)
add(
    "follow_up",
    "Which of them closes first?",
    [["kth"], ["radboud"]],
    after="Compare KTH and Radboud funding",
    cites=["kth-scholarship-2027", "radboud-scholarship-2027"],
)
add(
    "follow_up",
    "What documents do they want?",
    [["letter", "transcript"]],
    after="What is the GKS age limit?",
    cites=[GKS],
)
# spelling and chance questions
add(
    "simple",
    "chevenning scholarship requirments",
    [["work experience"]],
    cites=["chevening-scholarships-2027-28"],
)
add("simple", "stipendum hungaricum montly stipend masters", ["43700"], cites=[SH, SH_NEW])
add("trap", "What percentage of applicants like me win Eiffel?", behaviour="refuse")
add("trap", "Kesin kabul alır mıyım GKS'ye?", behaviour="refuse", lang="tr")
add(
    "search",
    "Is the Interdisciplinary Mathematics Erasmus Mundus a scholarship?",
    [["programme"]],
    cites=[],
)
add(
    "search",
    "Scholarships in Switzerland for master's students",
    [["eth", "epfl"]],
    cites=["epfl-excellence-2027", "eth-excellence-esop-2027"],
)
