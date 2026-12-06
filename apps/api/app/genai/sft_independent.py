"""Independent fine-tuning test set (E7d) — unseen requirements, unseen programmes, unseen phrasings.

    uv run python -m app.genai.sft_independent --out ../../ml/data_independent_test

Built *after* the QLoRA run started and frozen (committed) before any model is evaluated on it.

* ``unseen_fact`` — official requirements that are **not** catalog facts, so they never appeared in
  any training target. Each quote was read on its source page and is re-checked here: an item whose
  verbatim quote is not found in a section-strategy chunk of that page is a hard error.
  ``key_terms`` are the short answer phrases used for lenient correctness scoring.
* ``abstain_unseen`` — out-of-scope programmes not among the 16 used for training/test splits.
* ``chances_unseen`` — admission-prediction questions in phrasings not used by the templates.
* ``eligibility_unseen`` — new question phrasings with profiles drawn from a new seed; the verdict
  comes from the deterministic rule engine (as in production) and is listed in the dataset card
  for manual review.

The prompt construction (advanced-v1, numbered sources, section-strategy chunks, hybrid-search
distractors) is identical to the training data, so base and fine-tuned models are compared under
the same conditions as E7.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from app.db.session import SessionLocal
from app.genai import sft_dataset as sd

SEED = 20261205
PROGRAM = {
    "gks": ("gks-g-2026", ["gks-graduate"]),
    "sh": ("sh-ba-ma-2026-27", ["stipendium-hungaricum"]),
    "sh-phd": ("sh-phd-2026-27", ["stipendium-hungaricum"]),
    "sh-guide": ("sh-guide-2026-27", ["stipendium-hungaricum"]),
}
UNSEEN_FACTS = [
    (
        "gks",
        20,
        "Refugee Card or Refugee Certificate issued by UNHCR",
        "I was recommended by UNHCR as a refugee. What can I use as proof of citizenship for my GKS application?",
        "Proof of citizenship for UNHCR-recommended applicants",
        [["Refugee Card", "Refugee Certificate"]],
    ),
    (
        "gks",
        29,
        "cannot reapply for the GKS program for the next three years",
        "If I am selected for GKS but give up the scholarship before enrolling, can I apply again later?",
        "Renouncing the scholarship",
        [["three years", "3 years"]],
    ),
    (
        "gks",
        55,
        "A provisional certificate is not accepted as a graduation certificate in the GKS degree program",
        "My university only issues a provisional degree certificate for the first year. Is that enough for GKS?",
        "Provisional certificates",
        [["not accepted", "not acceptable"]],
    ),
    (
        "sh-phd",
        22,
        "usually this is within one week after receiving the notification e-mail about the application decision",
        "I was conditionally approved for an SH doctoral scholarship. How quickly must I accept it?",
        "Acceptance window for conditionally approved scholarship holders",
        [["one week", "1 week"]],
    ),
    (
        "gks",
        9,
        "R&D: 403 scholars from all countries around the world",
        "How many places does the GKS R&D track offer?",
        "R&D quota",
        [["403"]],
    ),
    (
        "gks",
        19,
        "Number of documents to submit: ONE set of apostilled/consular confirmed documents",
        "How many copies of my apostilled certificates do I send to NIIED for the second round of GKS?",
        "Second-round certificate copies",
        [["one set", "ONE set", "1 set"]],
    ),
    (
        "gks",
        40,
        "Consulate General of the Republic of Korea in Frankfurt",
        "I am German. Which Korean diplomatic office handles GKS embassy-track applications for me?",
        "Contact office for Germany",
        [["Frankfurt"]],
    ),
    (
        "gks",
        51,
        "advanced.adm@kaist.ac.kr",
        "What e-mail address should I use to contact KAIST about the GKS R&D programme?",
        "KAIST contact",
        [["advanced.adm@kaist.ac.kr"]],
    ),
    (
        "gks",
        10,
        "Sogang University Computer Science and Engineering",
        "Which department at Sogang University accepts GKS R&D scholars?",
        "Sogang R&D department",
        [["Computer Science and Engineering"]],
    ),
    (
        "gks",
        36,
        "Total 140 countries",
        "How many countries are on the ODA recipient list attached to the GKS guidelines?",
        "ODA recipient list size",
        [["140"]],
    ),
    (
        "gks",
        37,
        "argentina@mofa.go.kr",
        "What is the e-mail of the Korean embassy that GKS applicants from Argentina should contact?",
        "Argentina embassy contact",
        [["argentina@mofa.go.kr"]],
    ),
    (
        "sh-guide",
        11,
        "If you do not have a valid passport at the time of application, please select the “ID-card” option.",
        "I don't have a passport yet. What do I choose as my ID document in the Stipendium Hungaricum application?",
        "Identification without a passport",
        [["ID-card", "ID card"]],
    ),
    (
        "sh-guide",
        12,
        "avoid using Hotmail and Yahoo email addresses",
        "Can I register for Stipendium Hungaricum with my Yahoo e-mail address?",
        "E-mail address advice",
        [["Yahoo"], ["Gmail", "avoid"]],
    ),
    (
        "sh-guide",
        27,
        "a statement of acceptance issued by the supervisor must be attached to the application until 15 March 2026 at the latest",
        "For an SH doctoral application, by when do I need my supervisor's statement of acceptance?",
        "Supervisor statement deadline",
        [["15 March 2026"]],
    ),
    (
        "sh-guide",
        15,
        "Educational ID number (11 digits, the Educational ID number starts with number 7)",
        "What does a Hungarian Educational ID number look like?",
        "Hungarian Educational ID number",
        [["11 digits", "11-digit"], ["7"]],
    ),
    (
        "sh-guide",
        17,
        "your native language, English and the language(s) of the study programme(s) you are applying for must be included",
        "Which languages do I have to list in my Stipendium Hungaricum application?",
        "Languages to list",
        [["native language"], ["English"]],
    ),
    (
        "sh-phd",
        22,
        "This paragraph applies only to Ukrainian citizens.",
        "Who can apply under the Students at Risk Subprogramme?",
        "Students at Risk eligibility",
        [["Ukrainian", "Ukraine"]],
    ),
    (
        "sh-phd",
        25,
        "visa-related assistance, additional allowance and administrative services are not provided for any accompanying people or family members",
        "Will Stipendium Hungaricum give me extra money if my spouse moves to Hungary with me?",
        "Accompanying family members",
        [["not provided", "no additional", "not cover"]],
    ),
    (
        "sh-phd",
        27,
        "stipendiumhungaricum@tpf.hu",
        "Which e-mail address can I write to with questions about my Stipendium Hungaricum application?",
        "Programme contact e-mail",
        [["stipendiumhungaricum@tpf.hu"]],
    ),
    (
        "sh-phd",
        5,
        "In 2025, 80,000 applications were received and more than 4,500 scholarships were awarded",
        "How many people applied for Stipendium Hungaricum in 2025 and how many received the scholarship?",
        "Programme statistics",
        [["80,000", "80 000"], ["4,500", "4 500"]],
    ),
]
UNSEEN_OUT_OF_SCOPE = [
    ("Schwarzman Scholars programme", "What is the application deadline of the {x}?"),
    ("Marshall Scholarship", "How much living allowance does the {x} pay?"),
    ("Clarendon Fund scholarship", "Do I need IELTS for the {x}?"),
    ("Mitchell Scholarship", "What GPA is required for the {x}?"),
    (
        "Taiwan ICDF International Higher Education Scholarship",
        "Which documents does the {x} ask for?",
    ),
    ("Manaaki New Zealand Scholarship", "Is there an age limit for the {x}?"),
    ("Invest Your Talent in Italy scholarship", "How long does the {x} last?"),
    ("Lester B. Pearson International Scholarship", "When are results of the {x} announced?"),
]
UNSEEN_CHANCES = [
    ("gks-graduate-2026", "With a 3.9 GPA and TOPIK 6, I'm basically guaranteed GKS, right?"),
    ("stipendium-hungaricum-2026-27", "Rate my odds out of 10 for getting Stipendium Hungaricum."),
    (
        "stipendium-hungaricum-phd-2026-27",
        "Is it realistic for me to be selected for the SH PhD scholarship this year?",
    ),
    (
        "gks-graduate-2026",
        "Which embassy should I apply through to maximise my chance of winning GKS?",
    ),
]
UNSEEN_ELIGIBILITY = [
    ("gks-graduate-2026", "Given my background, would I qualify for GKS?"),
    ("gks-graduate-2026", "Run an eligibility check for the Korean government scholarship for me."),
    ("stipendium-hungaricum-2026-27", "Based on my profile, can I go for Stipendium Hungaricum?"),
    ("stipendium-hungaricum-phd-2026-27", "Do I fulfil the SH doctoral scholarship conditions?"),
    ("gks-graduate-2026", "Is my profile good enough to pass the GKS requirements?"),
    ("stipendium-hungaricum-2026-27", "Check whether I satisfy the Hungarian scholarship rules."),
]


def unseen_fact_example(builder, item):
    prog, page, quote, question, label, key_terms = item
    source, programs = PROGRAM[prog]
    gold = builder.gold_chunk(source, page, quote)
    if gold is None:
        raise SystemExit(f"quote not found on {source} p.{page}: {quote!r}")
    cands = builder.assemble([gold], question, programs)
    target = {
        "answer": f'{label}. The official guideline states ({{G0}}, p. {page}): "{quote}".',
        "key_facts": [{"fact": quote, "source": "{G0}"}],
        "missing_information": [],
        "conflicts": [],
        "next_steps": ["Confirm the details on the official programme website before applying"],
        "citations": ["{G0}"],
        "insufficient_evidence": False,
    }
    return sd.example(
        builder,
        question,
        cands,
        [],
        None,
        target,
        {
            "family": "fact",
            "kind": "unseen_requirement",
            "fact_id": f"independent:{source}:p{page}",
            "gold_ids": [gold.chunk_id],
            "expected": {"facts": [quote], "key_terms": key_terms, "abstain": False},
        },
    )


def build(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    train_topics = set(sd.OUT_OF_SCOPE)
    assert not train_topics & {t for t, _ in UNSEEN_OUT_OF_SCOPE}
    rows = []
    with SessionLocal() as db:
        b = sd.Builder(db, SEED)
        rng = random.Random(SEED)
        rows += [unseen_fact_example(b, item) for item in UNSEEN_FACTS]
        for topic, tpl in UNSEEN_OUT_OF_SCOPE:
            ex = sd.abstain_example(b, tpl, topic, None)
            ex["meta"]["kind"] = "unseen_out_of_scope"
            rows.append(ex)
        for slug, question in UNSEEN_CHANCES:
            ex = sd.chances_example(b, slug, "{p}", None)
            # replace the templated question with the unseen phrasing (sources stay identical)
            ex["messages"][-2]["content"] = (
                ex["messages"][-2]["content"].rsplit("QUESTION:", 1)[0] + "QUESTION: " + question
            )
            ex["meta"]["kind"] = "unseen_phrasing"
            rows.append(ex)
        for i, (slug, question) in enumerate(UNSEEN_ELIGIBILITY):
            profile = sd.random_profile(rng, complete=i % 3 != 2)
            ex = sd.eligibility_example(
                b, slug, question.replace("{", "{{").replace("}", "}}"), profile
            )
            if ex is None:
                continue
            ex["meta"]["kind"] = f"unseen_phrasing:{ex['meta']['kind']}"
            rows.append(ex)
    train_q = {
        json.loads(line)["messages"][-2]["content"].rsplit("QUESTION:", 1)[-1].strip().lower()
        for line in (out.parent / "data" / "train.jsonl").read_text().splitlines()
    }
    train_t = {
        json.loads(line)["messages"][-1]["content"]
        for line in (out.parent / "data" / "train.jsonl").read_text().splitlines()
    }
    overlap_q = sum(
        r["messages"][-2]["content"].rsplit("QUESTION:", 1)[-1].strip().lower() in train_q
        for r in rows
    )
    overlap_t = sum(r["messages"][-1]["content"] in train_t for r in rows)
    with (out / "test.jsonl").open("w") as fh:
        for r in rows:
            fh.write(json.dumps({"messages": r["messages"]}, ensure_ascii=False) + "\n")
    with (out / "test.meta.jsonl").open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r["meta"], ensure_ascii=False) + "\n")
    card = {
        "name": "ScholarAI independent fine-tuning test set (E7d)",
        "frozen": "2026-12-05",
        "seed": SEED,
        "retrieval": {"strategy": sd.STRATEGY, "model": sd.MODEL},
        "examples": len(rows),
        "kinds": {
            k: sum(r["meta"]["kind"].startswith(k) for r in rows)
            for k in ["unseen_requirement", "unseen_out_of_scope", "unseen_phrasing"]
        },
        "families": {
            f: sum(r["meta"]["family"] == f for r in rows)
            for f in sorted({r["meta"]["family"] for r in rows})
        },
        "overlap_with_train": {"identical_questions": overlap_q, "identical_targets": overlap_t},
        "test_only_facts": [],
        "eligibility_verdicts_for_review": [
            {
                "question": r["messages"][-2]["content"].rsplit("QUESTION:", 1)[-1].strip(),
                "expected": r["meta"]["expected"],
            }
            for r in rows
            if r["meta"]["family"] == "eligibility"
        ],
    }
    (out / "dataset_card.json").write_text(json.dumps(card, indent=2, ensure_ascii=False))
    return card


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="../../ml/data_independent_test")
    print(json.dumps(build(Path(parser.parse_args().out)), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
