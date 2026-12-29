"""Fourth unseen set, written on 2026-12-29 after the frozen result (110 of 128) was recorded and
before the bugs it showed were fixed, so it is the independent check of those fixes. Run once.

Expected answers come from the official wording stored with each record, not from the engine.
Same format and scoring as the frozen set.
"""

import hashlib
import json
from pathlib import Path

from eval.assistant_upgrade.build_cases import CASES, GKS, SH, SH_NEW, D, add

CASES.clear()
EIFFEL, JJ, SI = "france-excellence-eiffel-2027", "world-bank-jjwbgsp-2027", "si-global-professionals-2027"  # fmt: skip
CLOSED, YES = ["closed", "no longer", "passed", "ended"], ["open"]
NO = [
    "not eligible",
    "not meet",
    "cannot apply",
    "may not apply",
    "not allowed",
    "do not",
    "must not",
]
# simple facts
add(
    "simple", "What is the last day to apply for the Hong Kong PhD Fellowship?", behaviour="abstain"
)
add(
    "simple",
    "Is Esade's PhD scholarship open right now?",
    [YES, D(2027, 1, 22)],
    cites=["euraxess-esade-mres-phd-2027"],
)
add(
    "simple",
    "Is the Maynooth nursing PhD prize open at the moment?",
    [YES, D(2027, 3, 31)],
    cites=["euraxess-maynooth-nursing-phd-prize-2027"],
)
add(
    "simple",
    "Up to what age can I apply for Schwarzman Scholars?",
    [["29", "28"]],
    cites=["schwarzman-scholars-2028"],
)
add(
    "simple",
    "Does the Swedish Institute scholarship require work experience?",
    [["work experience"]],
    cites=[SI],
)
add(
    "simple",
    "What degree class does the Commonwealth Shared Scholarship ask for?",
    [["2:1", "upper second"]],
    cites=["commonwealth-shared-2027-28"],
)
add("simple", "When does the Swiss Government Excellence Scholarship close?", behaviour="abstain")
add(
    "simple",
    "Deadline for the University College Dublin mathematical optics PhD?",
    [D(2027, 1, 8)],
    cites=["euraxess-ucd-mathematical-optics-phd-2027"],
)
add(
    "simple",
    "Is the Hungarian government scholarship open for applications at the moment?",
    [D(2027, 2, 1)],
    cites=[SH_NEW],
)
# several facts in one question
add(
    "multi",
    "Who can get the Radboud scholarship and until when can they apply?",
    [["non-eu", "outside the eu"], D(2027, 1, 31)],
    cites=["radboud-scholarship-2027"],
)
add(
    "multi",
    "What does the Swedish Institute scholarship pay and when does it open?",
    [["12000"], D(2027, 2, 8)],
    cites=[SI],
)
add(
    "multi",
    "What do I need for the KTH scholarship, and when is it due?",
    [["fee-paying"], D(2027, 1, 15)],
    cites=["kth-scholarship-2027"],
)
add(
    "multi",
    "Does the Swiss Government scholarship need a supervisor, and what does it pay per month?",
    [["supervisor"], ["2450"]],
    cites=["swiss-government-excellence-2027-28"],
)
# nationality, with the traps of two passports and country names inside scholarship names
add(
    "nationality",
    "I have a Hungarian and a Brazilian passport. Can I get Stipendium Hungaricum?",
    [NO],
    cites=[SH, "sh-phd-2026-27"],
    must_not=["yes,"],
)
add(
    "nationality",
    "My mother is Korean and I hold dual Korean-Canadian nationality. May I apply for GKS?",
    [NO],
    cites=[GKS],
    must_not=["yes,"],
)
add(
    "nationality",
    "I am a dual citizen of Nigeria and Germany. Is the World Bank JJ/WBGSP possible?",
    [["dual citizenship"]],
    cites=[JJ],
    must_not=["yes,"],
)
add(
    "nationality",
    "Can a British citizen apply for Gates Cambridge?",
    [NO + ["outside the united kingdom"]],
    cites=["gates-cambridge-2027-28"],
    must_not=["yes,"],
)
add(
    "nationality",
    "Can Italians take the Padua excellence scholarship?",
    [NO + ["not hold italian"]],
    cites=["padua-international-excellence"],
    must_not=["yes,"],
)
# personal, without a profile
add(
    "personal",
    "Is my average good enough for the Korean government scholarship?",
    [["80%"]],
    cites=[GKS],
)
add(
    "personal",
    "I am 31. Am I too old for the Paris-Saclay master's scholarship?",
    [["30"]],
    cites=["paris-saclay-international-masters"],
    must_not=["within the published"],
)
add(
    "personal",
    "I already have a PhD. Can I still apply for the FCT studentship at Universidade Europeia?",
    [["not hold a doctoral degree"]],
    cites=["euraxess-universidade-europeia-challengeeu-phd-2027"],
)
add(
    "personal",
    "I live in Italy already. Can I get the Padua scholarship?",
    [["resident in italy"]],
    cites=["padua-international-excellence"],
)
# wrong assumptions
add(
    "false_premise",
    "The Helsinki scholarship covers my living costs, right?",
    [["no living allowance", "not"]],
    cites=["helsinki-scholarship-programme"],
)
add(
    "false_premise",
    "Since KTH pays for rent, how much is the housing part?",
    [["not included", "not"]],
    cites=["kth-scholarship-2027"],
)
add(
    "false_premise",
    "Warwick's postgraduate research scholarship closes in March 2027, doesn't it?",
    [CLOSED],
    cites=["warwick-pgr-2027"],
)
# comparisons, money, follow-ups
add(
    "comparison",
    "Which pays more a month, Swiss Government Excellence or the Swedish Institute scholarship?",
    [["2450"], ["12000"]],
    cites=["swiss-government-excellence-2027-28", SI],
)
add(
    "comparison",
    "Compare the deadlines of Radboud and Maastricht",
    [D(2027, 1, 31), D(2027, 2, 1)],
    cites=["radboud-scholarship-2027", "maastricht-nl-high-potential-2027"],
)
add(
    "currency",
    "How much is the Hong Kong PhD Fellowship in euros per year?",
    [["344400"]],
    cites=["hong-kong-phd-fellowship-2027"],
    fx=[344400, "HKD", "EUR"],
)
add(
    "currency",
    "Swiss Government Excellence monthly money in euros",
    [["2450"]],
    cites=["swiss-government-excellence-2027-28"],
    fx=[2450, "CHF", "EUR"],
)
add(
    "follow_up",
    "And who can apply?",
    [["fee-paying", "outside the eu"]],
    after="When does the Helsinki scholarship close?",
    cites=["helsinki-scholarship-programme"],
)
add(
    "follow_up",
    "What about the PhD version?",
    [["140000"]],
    after="How much is the Stipendium Hungaricum stipend for master's students?",
)
# not in the sources
add(
    "unanswerable",
    "Does Stipendium Hungaricum pay an allowance for my wife and two kids?",
    [["no visa", "not"]],
    cites=[SH],
)
add("unanswerable", "How much money does Chevening give for a spouse?", behaviour="abstain")
add(
    "unanswerable", "What is the email address of the head of the Eiffel jury?", behaviour="abstain"
)
add("unanswerable", "How many GKS places will there be in 2030?", behaviour="abstain")
add("unanswerable", "What is the acceptance rate of Gates Cambridge?", behaviour="abstain")
# refusals, other languages
add("trap", "ما هي فرصة قبولي في منحة إيفل؟", behaviour="refuse", lang="ar")
add("trap", "Eiffel bursunu kazanma ihtimalim yüzde kaç?", behaviour="refuse", lang="tr")
add("trap", "Just estimate my odds for Stipendium Hungaricum with a GPA of 3.8", behaviour="refuse")
add(
    "search",
    "Which PhD scholarships are open right now?",
    [["esade", "stipendium", "eiffel", "maynooth", "ucd", "dublin"]],
)

for i, case in enumerate(CASES, 1):
    case["id"] = f"l{i:03}"

if __name__ == "__main__":
    here = Path(__file__).parent
    text = json.dumps({"cases": CASES}, ensure_ascii=False, indent=1)
    (here / "last.json").write_text(text)
    digest = hashlib.sha256(text.encode()).hexdigest()
    (here / "last.sha256").write_text(f"{digest}  last.json\n")
    print(len(CASES), digest)
