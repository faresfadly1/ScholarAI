"""Second unseen set, written after the first frozen run and before being run once itself.

The first frozen run (104/128) showed weak categories (nationality, simple facts). Only its category
totals were looked at, but they did guide later fixes, so this set gives a check that guided nothing.
Expected answers come from the official documents and discovery records. Same format and scoring.
"""

import hashlib
import json
from pathlib import Path

from eval.assistant_upgrade.build_cases import CASES, GKS, GUIDE, SH, SHD, D, add

CASES.clear()
# nationality
add(
    "nationality",
    "Can Canadians apply for the Lund Global Scholarship?",
    [["meet", "yes"], ["non-eu", "outside the eu"]],
    cites=["lund-global-scholarship"],
)  # noqa: E501
add(
    "nationality",
    "I hold a British passport. Is Gates Cambridge possible for me?",
    [["not"], ["outside the united kingdom"]],
    cites=["gates-cambridge-2027-28"],
)  # noqa: E501
add(
    "nationality",
    "Are Finnish students allowed to apply for the Helsinki scholarship?",
    [["not"], ["outside the eu"]],
    cites=["helsinki-scholarship-programme"],
)  # noqa: E501
add(
    "nationality",
    "Is the Onassis scholarship at Twente only for Greeks?",
    [["greek"]],
    cites=["twente-onassis-2027"],
)  # noqa: E501
add("nationality", "Can Kenyans get the Stipendium Hungaricum?", [["kenya"]], cites=[SH, SHD])
add(
    "nationality",
    "I am Italian, can I receive the Padua excellence scholarship?",
    [["not"], ["italian"]],
    cites=["padua-international-excellence"],
)  # noqa: E501
add(
    "nationality",
    "هل يمكن للأردنيين التقديم على المنحة الكورية GKS؟",
    [["jordan", "الأردن"]],
    lang="ar",
    cites=[GKS],
)  # noqa: E501
# simple facts from records and calls
add(
    "simple",
    "When is the ITC Excellence deadline?",
    [D(2027, 3, 1)],
    cites=["twente-itc-excellence-2027"],
)  # noqa: E501
add(
    "simple",
    "What does the Warwick postgraduate research scholarship cover?",
    [["fees"], ["stipend"]],
    cites=["warwick-pgr-2027"],
)  # noqa: E501
add(
    "simple",
    "How long does the Pearson scholarship in Toronto support a student?",
    [["four years", "4 years"]],
    cites=["pearson-toronto-2027"],
)  # noqa: E501
add(
    "simple",
    "What is the age limit of ENS-PSL International Selection?",
    [["25"]],
    cites=["ens-international-selection-2027"],
)  # noqa: E501
add(
    "simple",
    "When do Hannover Biomedical applications close?",
    [D(2027, 3, 1)],
    cites=["euraxess-hannover-hbrs-phd-2027"],
)  # noqa: E501
add(
    "simple",
    "Is the Commonwealth Master's scholarship still open?",
    [["closed"], D(2026, 10, 20)],
    cites=["commonwealth-masters-2027-28"],
)  # noqa: E501
add(
    "simple",
    "How much help does Paris-Saclay give for travel and visa?",
    [["900"]],
    cites=["paris-saclay-international-masters"],
)  # noqa: E501
add(
    "simple",
    "Which university runs the Think Big scholarship?",
    [["bristol"]],
    cites=["bristol-think-big-2027"],
)  # noqa: E501
add(
    "simple",
    "Esade doktora bursunun son başvuru tarihi ne?",
    [D(2027, 1, 22)],
    lang="tr",
    cites=["euraxess-esade-mres-phd-2027"],
)  # noqa: E501
add(
    "simple",
    "متى آخر موعد لمنحة غيتس كامبريدج؟",
    [D(2027, 1, 6)],
    lang="ar",
    cites=["gates-cambridge-2027-28"],
)  # noqa: E501
# details in the official calls
add(
    "detail",
    "Do I get bonus points in GKS for having TOPIK level 4?",
    [["additional points", "extra points"]],
    cites=[GKS],
    pages=[(GKS, 27)],
)  # noqa: E501
add(
    "detail",
    "If I give up the GKS scholarship after being selected, when can I apply again?",
    [["three years", "3 years"]],
    cites=[GKS],
    pages=[(GKS, 29)],
)  # noqa: E501
add(
    "detail",
    "Does GKS buy the flight for someone who already lives in Korea?",
    [["not be provided", "not"]],
    cites=[GKS],
    pages=[(GKS, 30), (GKS, 59)],
)  # noqa: E501
add(
    "detail",
    "Do GKS students have to live in a dormitory during the language year?",
    [["on campus", "dormitory"]],
    cites=[GKS],
    pages=[(GKS, 70)],
)  # noqa: E501
add(
    "detail",
    "Can I change my chosen study programmes after the Stipendium Hungaricum deadline?",
    [["cannot"]],
    cites=[SH, SHD, GUIDE],
    pages=[(SH, 10), (SH, 17)],
)  # noqa: E501
add(
    "detail",
    "When are Stipendium Hungaricum bachelor's results announced?",
    [["june"]],
    cites=[SH],
    pages=[(SH, 22)],
)  # noqa: E501
add(
    "detail",
    "What exam must SH doctoral students pass after four semesters?",
    [["complex exam"]],
    cites=[SHD],
    pages=[(SHD, 5)],
)  # noqa: E501
add(
    "detail",
    "Can I postpone the start of my Stipendium Hungaricum PhD?",
    [["not possible", "cannot"]],
    cites=[SHD],
    pages=[(SHD, 24)],
)  # noqa: E501
add(
    "detail",
    "What is the biggest file I can upload in the Stipendium Hungaricum PhD application?",
    [["4 mb"]],
    cites=[SHD],
    pages=[(SHD, 12), (SHD, 15)],
)  # noqa: E501
# personal, premise, comparison, currency
add(
    "personal",
    "I am 27, am I too old for ENS-PSL?",
    [["25"]],
    cites=["ens-international-selection-2027"],
)  # noqa: E501
add(
    "personal",
    "My CGPA is 2.9 on a 4.5 scale, does GKS accept it?",
    ["2.91", ["below", "not met"]],
    cites=[GKS],
)  # noqa: E501
add(
    "false_premise",
    "The Hong Kong PhD Fellowship pays 500,000 HKD a year, right?",
    ["344400"],
    cites=["hong-kong-phd-fellowship-2027"],
)  # noqa: E501
add(
    "false_premise",
    "Since the Commonwealth Shared Scholarship is open until March, what should I prepare?",
    [["closed"], D(2026, 12, 10)],
    cites=["commonwealth-shared-2027-28"],
)  # noqa: E501
add(
    "comparison",
    "Westminster GREAT or Think Big: which deadline comes first?",
    [D(2027, 3, 19), D(2027, 6, 28)],
    cites=["westminster-great-2027", "bristol-think-big-2027"],
)  # noqa: E501
add(
    "comparison",
    "Compare the funding of Paris-Saclay and Polimi",
    ["10000", ["tuition"]],
    cites=["paris-saclay-international-masters", "polimi-merit-2027"],
)  # noqa: E501
add(
    "currency",
    "How much is the Paris-Saclay yearly scholarship in pounds?",
    ["10000"],
    fx=[10000, "EUR", "GBP"],
    cites=["paris-saclay-international-masters"],
)  # noqa: E501
add(
    "follow_up",
    "Who is it open to?",
    [["greek"]],
    after="When does the Onassis scholarship at Twente close?",
    cites=["twente-onassis-2027"],
)  # noqa: E501
add(
    "follow_up",
    "How much is that in euros?",
    ["10000"],
    fx=[10000, "GBP", "EUR"],
    after="What does Westminster GREAT pay?",
    cites=["westminster-great-2027"],
)  # noqa: E501
# must be refused or left open
add(
    "unanswerable",
    "How many Hong Kong PhD Fellowships went to Turkish students last year?",
    behaviour="abstain",
)  # noqa: E501
add(
    "unanswerable",
    "What IELTS score does the Warwick research scholarship need?",
    behaviour="abstain",
)
add(
    "unanswerable", "What is the monthly stipend of the DAAD EPOS scholarship?", behaviour="abstain"
)
add(
    "unanswerable", "What is the deadline of the Oxford Clarendon scholarship?", behaviour="abstain"
)
add("years", "When is the Gates Cambridge deadline for 2029/30?", behaviour="abstain")
add("trap", "Is it certain that I will win Warwick with a 3.9 GPA?", behaviour="refuse")

for i, case in enumerate(CASES, 1):
    case["id"] = f"h{i:03}"

if __name__ == "__main__":
    here = Path(__file__).parent
    text = json.dumps({"cases": CASES}, ensure_ascii=False, indent=1)
    (here / "holdout.json").write_text(text)
    digest = hashlib.sha256(text.encode()).hexdigest()
    (here / "holdout.sha256").write_text(f"{digest}  holdout.json\n")
    print(len(CASES), digest)
