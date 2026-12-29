"""Development questions for the sentence search: question, document, wording of the right sentence.

Used for tuning only. `python -m eval.assistant_upgrade.dev_search [-v]` prints how often the right
sentence is shown (first two) and found at all (first five).
"""

import re
import sys
from datetime import date

from app.assistant import engine
from app.assistant.understand import understand
from app.db.session import SessionLocal
from app.discovery import store

G, B, P, S = ["gks-g-2026"], ["sh-ba-ma-2026-27"], ["sh-phd-2026-27"], ["sh-dissertation-2026"]
QUESTIONS = [
    ("If I give up the GKS scholarship after being selected, when can I apply again?", G, r"cannot reapply .*three years|three years"),
    ("Does GKS buy the flight for someone who already lives in Korea?", G, r"entry airfare.*(not|NOT)|not be provided with the entry airfare"),
    ("When are Stipendium Hungaricum bachelor's results announced?", B, r"end of June"),
    ("What is the biggest file I can upload in the Stipendium Hungaricum PhD application?", P, r"4 MB"),
    ("I graduated from a Korean university, can I still apply to GKS?", G, r"NOT eligible to apply|Korean high school"),
    ("Do GKS papers have to be in English?", G, r"English or Korean|in Korean or English"),
    ("Will GKS tell me if I passed each round?", G, r"do not inform applicants individually"),
    ("Can I correct the university after GKS makes its final decision?", G, r"cannot revise the university"),
    ("My grandfather fought in the Korean War, does it help with GKS?", G, r"Korean War"),
    ("Does GKS pay the insurance for travelling to Korea?", G, r"Insurance premiums"),
    ("Can I send my GKS application straight to NIIED?", G, r"does not accept applications directly"),
    ("Is a notarized copy enough for GKS?", G, r"notary public|will not be accepted"),
    ("My name is different on my diploma and passport, what do I do for GKS?", G, r"name on their passport|names are different"),
    ("Can GKS transfer my old credits?", G, r"Transfer credits"),
    ("Is IELTS mandatory for GKS?", G, r"optional|not required|without them"),
    ("What if I don't have a graduation certificate yet for GKS?", G, r"expected to graduate|July 31, 2026"),
    ("How many departments can I choose on the university track of GKS?", G, r"ONE (university|department)"),
    ("Where do I download the recommendation letter form for GKS?", G, r"Form 5|download the Letter"),
    ("Who has to sign the GKS recommendation letter?", G, r"signed by the recommender"),
    ("What happens in GKS if I do not reach TOPIK level 3 in the language year?", G, r"TOPIK (level )?3|fail to achieve"),
    ("Can I live off campus during the GKS language program?", G, r"live on campus"),
    ("Do I have to send printed documents for Stipendium Hungaricum?", B, r"hard cop"),
    ("Can I just save my Stipendium Hungaricum application without submitting it?", B, r"saved"),
    ("Is the Stipendium Hungaricum enough to live on in Budapest?", B, r"does not (fully )?cover|contribution to the living"),
    ("How long does it take to get a visa for Hungary?", B, r"30 days"),
    ("Can I apply through another country's sending partner for SH?", B, r"nationality|same citizenship"),
    ("Does Stipendium Hungaricum pay for my flight?", B, r"travel"),
    ("Can I bring my kids with Stipendium Hungaricum?", B, r"family members"),
    ("I got Stipendium Hungaricum before, may I apply for it again?", B, r"re-apply|previously"),
    ("How many programmes may I select in Stipendium Hungaricum?", B, r"TWO different|two (different )?study"),
    ("Which subjects have priority in Stipendium Hungaricum?", B, r"STEM"),
    ("Can I start my Stipendium Hungaricum one semester later?", B, r"postpone"),
    ("Do I have to learn Hungarian on Stipendium Hungaricum?", B, r"Hungarian (as a foreign )?language|Hungarian (language )?course"),
    ("Can SH holders work while studying?", B, r"work|employ"),
    ("Do I need a medical check for the SH doctoral application?", P, r"medical"),
    ("What are the two phases of the SH doctorate?", P, r"two different phases|first phase"),
    ("What if I cannot get the supervisor statement in time for SH PhD?", P, r"declaration|15 March"),
    ("How many points can a PhD applicant get in the SH exam?", P, r"100.point"),
    ("Can a doctoral student go abroad for research during SH?", P, r"abroad"),
    ("Who chooses the winners of the Stipendium Hungaricum PhD?", P, r"nomination|selection|decision|Host Institution"),
    ("Can I start the Dissertation Scholarship later than September?", S, r"no postponement"),
    ("What must the supervisor letter say for the Dissertation Scholarship?", S, r"professional opinion"),
    ("How long can the Dissertation Scholarship last?", S, r"5 months|five"),
    ("GKS'de yurtta kalmak zorunlu mu?", G, r"on campus|dormitor"),
    ("GKS için TOPIK puanı ek puan getirir mi?", G, r"additional points|extra points"),
    ("SH bursunda ailemi getirebilir miyim?", B, r"family members"),
    ("هل تغطي منحة GKS تذكرة الطيران لمن يقيم في كوريا؟", G, r"entry airfare.*(not|NOT)|not be provided with the entry airfare"),
    ("هل يمكنني تغيير الجامعة أثناء منحة GKS؟", G, r"NOT PERMITTED|cannot revise|transfer"),
    ("هل يمكن العمل أثناء دراسة ستيبنديوم هنغاريكوم؟", B, r"work|employ"),
    ("كم مدة استخراج التأشيرة لهنغاريا؟", B, r"30 days"),
]  # fmt: skip

#: The calls do not answer these: nothing should be shown.
UNANSWERED = [
    ("How many GKS scholars get married in Korea?", G), ("What should I wear at the GKS interview?", G),
    ("Can I keep a dog in the GKS dormitory?", G), ("Who is the director of NIIED?", G),
    ("What salary do GKS alumni earn?", G), ("Does GKS give me a laptop?", G),
    ("Which GKS university has the best engineering faculty?", G), ("Does GKS offer a loan?", G),
    ("What is the pass rate of the TOPIK exam?", G), ("How cold is it in Seoul in winter?", G),
    ("Is there a mobile app for Stipendium Hungaricum?", B), ("What is the average rent in Budapest?", B),
    ("Does Stipendium Hungaricum pay for a gym?", B), ("What grades did last year's Stipendium Hungaricum winners have?", B),
    ("Is Debrecen better than Szeged for Stipendium Hungaricum?", B), ("Does Stipendium Hungaricum help me find a job after graduation?", B),
    ("Can I buy a car during Stipendium Hungaricum?", B), ("How many hours do Stipendium Hungaricum students sleep?", B),
    ("Does the Dissertation Scholarship pay for printing the thesis?", S), ("What is the acceptance rate of the Stipendium Hungaricum PhD?", P),
    ("GKS bursunda evcil hayvan serbest mi?", G), ("هل تقدم منحة GKS حاسوبا محمولا؟", G),
]  # fmt: skip


def main():
    shown = found = 0
    captured = []
    original = engine.search
    engine.search = lambda *a, **k: captured.append(original(*a, **k)) or captured[-1]
    with SessionLocal() as db:
        records = store.rows(db)
        for question, keys, wanted in QUESTIONS:
            captured.clear()
            q = understand(question, records, today=date(2026, 12, 29))
            visible = engine.passages(db, q, keys)
            ranked = captured[-1] if captured else visible
            hits = [i for i, r in enumerate(ranked) if re.search(wanted, r["quote"], re.I)]
            ok = any(re.search(wanted, r["quote"], re.I) for r in visible)
            shown += ok
            found += bool(hits)
            if "-v" in sys.argv and not ok:
                print(f"\n{question} -> {hits[:1]} shown {len(visible)}")
                for r in ranked[:3]:
                    print(
                        f"   {r['score']:.2f} {r.get('similarity', 0):.2f} p{r['page']} {r['quote'][:170]}"
                    )
        wrong = [
            u
            for u, k in UNANSWERED
            if engine.passages(db, understand(u, records, today=date(2026, 12, 29)), k)
        ]
    print(f"\nshown for unanswered questions {len(wrong)}/{len(UNANSWERED)}: {wrong}")
    print(f"shown {shown}/{len(QUESTIONS)}, found in five {found}/{len(QUESTIONS)}")


if __name__ == "__main__":
    main()
