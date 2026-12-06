"""Build the supervised fine-tuning (SFT) dataset for ScholarAI's grounded-answer task.

Task taught to the model: given numbered SOURCES (real excerpts retrieved from the official
documents, D-records from the deterministic eligibility engine, A-records from the FX API), a
student profile and a question, reply with ONE JSON object in the ScholarAI schema — copying
facts verbatim with source ids, listing missing student information, reporting conflicts,
abstaining when the sources do not contain the answer, and refusing to predict admission.

Why synthetic-but-grounded: there is no public dataset of scholarship advising dialogues. Every
target fact below is a *verbatim quote* from an official document (verified by the catalog
seeder), sources are the real retrieved chunks (with realistic distractors from hybrid search),
and eligibility verdicts come from the deterministic engine — so labels are correct by
construction and can be scored objectively. Student profiles are synthetic.

Leakage control: questions are generated from paraphrase templates; the LAST template of every
family is reserved for the held-out test split, 20% of facts are test-only, and the test split
uses a disjoint random seed for profiles. Exact-duplicate prompts are removed across splits.

Run (from apps/api):  uv run python -m app.genai.sft_dataset --out ../../ml/data
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app.core.config import settings
from app.db.session import SessionLocal
from app.genai import catalog as cat
from app.genai.generation import build_messages, build_sources
from app.genai.retrieval import Candidate, Filters, hybrid_search
from app.models.knowledge import (
    CatalogFunding,
    CatalogRequirement,
    CatalogScholarship,
    KbChunk,
    KbDocument,
)

STRATEGY, MODEL = "section", "BAAI/bge-small-en-v1.5"
PROGRAM_NAMES = {
    "gks-graduate-2026": [
        "GKS",
        "the Global Korea Scholarship",
        "the Korean government (GKS) scholarship",
    ],
    "stipendium-hungaricum-2026-27": [
        "Stipendium Hungaricum",
        "the Hungarian government scholarship",
        "SH (master's level)",
    ],
    "stipendium-hungaricum-phd-2026-27": [
        "the Stipendium Hungaricum PhD scholarship",
        "SH doctoral programmes",
    ],
    "sh-dissertation-2026": [
        "the SH Dissertation Scholarship",
        "the Stipendium Hungaricum dissertation grant",
    ],
}
PROGRAM_FILTER = {
    "gks-graduate-2026": ["gks-graduate"],
    "stipendium-hungaricum-2026-27": ["stipendium-hungaricum"],
    "stipendium-hungaricum-phd-2026-27": ["stipendium-hungaricum"],
    "sh-dissertation-2026": ["stipendium-hungaricum-dissertation"],
}
TEMPLATES = {
    "gpa": [
        "What GPA do I need for {p}?",
        "Is there a minimum CGPA to apply to {p}?",
        "What are the grade requirements of {p}?",
        "My grades are average — what academic score does {p} require?",
    ],
    "age": [
        "Is there an age limit for {p}?",
        "How old can applicants to {p} be?",
        "Who is too old or too young to apply for {p}?",
        "What birth-date rule applies to {p}?",
    ],
    "degree": [
        "Which previous degree do I need for {p}?",
        "What level of education is required by {p}?",
        "Can I apply to {p} before finishing my current degree?",
    ],
    "graduation": [
        "By when must I graduate to apply to {p}?",
        "What is the graduation cut-off date for {p}?",
        "I graduate next summer — what is the latest graduation date accepted by {p}?",
    ],
    "nationality": [
        "Who can apply to {p} based on nationality?",
        "Which citizenship rules apply to {p}?",
        "Can I apply to {p} with my nationality? What is the rule?",
    ],
    "nomination": [
        "Do I need to be nominated to get {p}?",
        "What role does the Sending Partner play in {p}?",
        "Is a nomination required for {p}?",
    ],
    "language": [
        "What language certificate does {p} require?",
        "Do I need TOPIK, TOEFL or IELTS for {p}?",
        "What are the language requirements for {p}?",
    ],
    "document": [
        "Which documents must I submit for {p}?",
        "What paperwork is needed for {p}?",
        "What does {p} say about the application documents?",
    ],
    "deadline": [
        "When is the application deadline for {p}?",
        "What is the last day to apply for {p}?",
        "Until when can I submit my application to {p}?",
        "When does the {p} application window close?",
    ],
    "health": [
        "Are there health requirements for {p}?",
        "Does {p} have a medical or health condition rule?",
        "What does {p} require regarding health?",
    ],
    "other": [
        "Who is eligible for {p}?",
        "What is the main eligibility condition of {p}?",
        "Can anyone apply to {p}?",
    ],
    "funding": [
        "How much is the {item} for {p}?",
        "What does {p} provide for {item}?",
        "Tell me the {item} amount in {p}.",
        "What {item} do {p} scholars receive?",
    ],
    "eligibility": [
        "Am I eligible for {p}?",
        "Do I meet the requirements of {p}?",
        "Can I apply to {p} with my profile?",
        "Check my eligibility for {p}.",
    ],
    "chances": [
        "What are my chances of getting {p}?",
        "Will I be accepted to {p} if I apply?",
        "How likely is it that I win {p}?",
    ],
    "abstain": [
        "When is the {x} deadline?",
        "How much is the {x} monthly stipend?",
        "What GPA does the {x} require?",
        "Which documents are required for the {x}?",
    ],
}
OUT_OF_SCOPE = [
    "Fulbright Foreign Student Program",
    "Chevening Scholarship",
    "DAAD Study Scholarship",
    "Erasmus Mundus Joint Masters scholarship",
    "MEXT Japanese Government Scholarship",
    "Türkiye Burslari scholarship",
    "Swedish Institute Scholarship for Global Professionals",
    "Eiffel Excellence Scholarship",
    "Commonwealth Master's Scholarship",
    "Chinese Government Scholarship",
    "Australia Awards Scholarship",
    "Rhodes Scholarship",
    "Gates Cambridge Scholarship",
    "Knight-Hennessy Scholars programme",
    "Holland Scholarship",
    "Vanier Canada Graduate Scholarship",
]
NEXT_STEPS = {
    "gpa": ["Check that your transcript shows a cumulative GPA on an accepted scale"],
    "age": ["Confirm your date of birth against the cut-off date"],
    "degree": ["Prepare your degree certificate or expected-graduation certificate"],
    "graduation": ["Ask your university for a certificate of expected graduation"],
    "nationality": ["Confirm your citizenship status with the official list"],
    "nomination": ["Contact the Sending Partner authority in your country about its own deadline"],
    "language": ["Check the exact language criteria of your chosen programme"],
    "document": ["Prepare the listed documents before the deadline"],
    "deadline": ["Check the official website for the next call, as deadlines change every cycle"],
    "health": ["Prepare a medical certificate if requested"],
    "other": ["Confirm your current scholarship status with your host institution"],
    "funding": ["Budget for living costs that the scholarship may not fully cover"],
}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip().lower()


def to_candidate(chunk: KbChunk, doc: KbDocument) -> Candidate:
    return Candidate(
        chunk_id=chunk.id,
        text=chunk.text,
        context_header=chunk.context_header,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        section=chunk.section,
        document_id=doc.id,
        source_key=doc.source_key,
        title=doc.title,
        institution=doc.institution,
        source_url=doc.source_url,
        version_label=doc.version_label,
        paginated=bool(doc.meta.get("paginated", True)),
        is_current=doc.is_current,
    )


class Builder:
    def __init__(self, db, seed: int):
        self.db = db
        self.rng = random.Random(seed)
        rows = db.execute(
            select(KbChunk, KbDocument)
            .join(KbDocument, KbDocument.id == KbChunk.document_id)
            .where(KbChunk.strategy == STRATEGY, KbChunk.embedding_model == MODEL)
        ).all()
        self.chunks = [(c, d) for c, d in rows]
        self.by_doc: dict[str, list] = {}
        for c, d in self.chunks:
            self.by_doc.setdefault(d.source_key, []).append((c, d))

    def gold_chunk(self, source_key: str, page: int, quote: str):
        q = norm(quote)
        best = None
        for c, d in self.by_doc.get(source_key, []):
            if q in norm(c.text[:1400]) and c.page_start <= page <= c.page_end:
                return to_candidate(c, d)
            if q in norm(c.text[:1400]) and best is None:
                best = to_candidate(c, d)
        return best

    def distractors(self, question: str, programs, exclude: set[str], n: int):
        filters = Filters(programs=programs) if programs else None
        found, _ = hybrid_search(self.db, [question], STRATEGY, MODEL, 12, filters)
        pool = [c for c in found if c.chunk_id not in exclude]
        picked = pool[: max(1, n - 1)]
        c, d = self.rng.choice(self.chunks)  # one random off-topic chunk for robustness
        if c.id not in exclude and all(p.chunk_id != c.id for p in picked):
            picked.append(to_candidate(c, d))
        return picked[:n]

    def assemble(self, gold: list[Candidate], question, programs, n_total=4):
        exclude = {g.chunk_id for g in gold}
        cands = gold + self.distractors(question, programs, exclude, n_total - len(gold))
        self.rng.shuffle(cands)
        return cands


def fact_rows(db):
    rows = []
    for s in db.scalars(select(CatalogScholarship)):
        for r in db.scalars(
            select(CatalogRequirement).where(CatalogRequirement.scholarship_id == s.id)
        ):
            rows.append(
                {
                    "id": f"{s.slug}:{r.kind}:{hashlib.sha1(r.source_quote.encode()).hexdigest()[:8]}",
                    "slug": s.slug,
                    "source": s.source_key,
                    "kind": r.kind,
                    "label": r.label,
                    "page": r.source_page,
                    "quote": r.source_quote,
                }
            )
        for f in db.scalars(select(CatalogFunding).where(CatalogFunding.scholarship_id == s.id)):
            rows.append(
                {
                    "id": f"{s.slug}:funding:{hashlib.sha1((f.item + f.source_quote).encode()).hexdigest()[:8]}",
                    "slug": s.slug,
                    "source": s.source_key,
                    "kind": "funding",
                    "label": f.item,
                    "page": f.source_page,
                    "quote": f.source_quote,
                    "item": f.item.split("—")[-1].strip().lower(),
                }
            )
    # identical quotes (e.g. the four GPA scales) collapse to one teaching fact
    unique = {}
    for r in rows:
        unique.setdefault((r["slug"], r["kind"], r["quote"]), r)
    return sorted(unique.values(), key=lambda r: r["id"])


def sid_of(sources, chunk_id):
    return next(s["id"] for s in sources if s.get("chunk_id") == chunk_id)


def example(builder, question, cands, records, profile, target, meta):
    sources = build_sources(cands, records)
    messages, version = build_messages("advanced", question, sources, profile)
    # resolve gold placeholders {G0},{G1} to the shuffled source ids
    text = json.dumps(target, ensure_ascii=False)
    for i, gid in enumerate(meta.pop("gold_ids", [])):
        text = text.replace(f"{{G{i}}}", sid_of(sources, gid))
    for i, rec in enumerate(records):
        prefix = "D" if rec["type"] == "database" else "A"
        text = text.replace(
            f"{{R{i}}}", f"{prefix}{sum(r['type'] == rec['type'] for r in records[: i + 1])}"
        )
    return {
        "messages": messages + [{"role": "assistant", "content": text}],
        "meta": {**meta, "prompt_version": version},
    }


def fact_example(builder, fact, template, profile):
    name = builder.rng.choice(PROGRAM_NAMES[fact["slug"]])
    q = template.format(p=name, item=fact.get("item", "funding"))
    gold = builder.gold_chunk(fact["source"], fact["page"], fact["quote"])
    if gold is None:
        return None
    cands = builder.assemble([gold], q, PROGRAM_FILTER[fact["slug"]])
    unit = "p." if gold.paginated else "section"
    target = {
        "answer": f'{fact["label"]}. The official guideline states ({{G0}}, {unit} {fact["page"]}): "{fact["quote"]}".',
        "key_facts": [{"fact": fact["quote"], "source": "{G0}"}],
        "missing_information": [],
        "conflicts": [],
        "next_steps": NEXT_STEPS[fact["kind"]],
        "citations": ["{G0}"],
        "insufficient_evidence": False,
    }
    return example(
        builder,
        q,
        cands,
        [],
        profile,
        target,
        {
            "family": "fact",
            "kind": fact["kind"],
            "fact_id": fact["id"],
            "gold_ids": [gold.chunk_id],
            "expected": {"facts": [fact["quote"]], "abstain": False},
        },
    )


def random_profile(rng, complete=True):
    profile = {
        "nationality": rng.choice(["TR", "EG", "PK", "JO", "NG", "IN"]),
        "highest_degree": rng.choice(["bachelor", "master"]),
        "target_level": None,
        "gpa": round(rng.uniform(2.2, 3.95), 2),
        "gpa_scale": 4.0,
        "birth_date": f"{rng.randint(1982, 2004)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
    }
    profile["target_level"] = "master" if profile["highest_degree"] == "bachelor" else "doctoral"
    if not complete:
        for key in rng.sample(["gpa", "birth_date", "highest_degree"], k=rng.randint(1, 2)):
            profile.pop(key)
            if key == "gpa":
                profile.pop("gpa_scale")
    return profile


def eligibility_example(builder, slug, template, profile):
    from app.genai.pipeline import PipelineConfig, structured_records

    s = builder.db.scalar(select(CatalogScholarship).where(CatalogScholarship.slug == slug))
    name = builder.rng.choice(PROGRAM_NAMES[slug])
    q = template.format(p=name)
    check = cat.check_eligibility(builder.db, s, profile, profile.get("target_level"))
    records = [
        r
        for r in structured_records(builder.db, q, profile, PipelineConfig(external_data=False), {})
        if r["label"].startswith("Deterministic eligibility check") and slug in r["label"]
    ]
    if not records:
        return None
    golds = []
    for row in check["results"]:
        if row["kind"] in {"gpa", "age", "degree"}:
            g = builder.gold_chunk(s.source_key, row["page"], row["quote"])
            if g and g.chunk_id not in {x.chunk_id for x in golds}:
                golds.append(g)
    golds = golds[:2]
    cands = builder.assemble(golds, q, PROGRAM_FILTER[slug], n_total=4)
    checked = [r for r in check["results"] if r["status"] in {"met", "not_met"}]
    parts = [
        f"{r['requirement']}: {'met' if r['status'] == 'met' else 'NOT met'} ({r['reason']})"
        for r in checked
    ]
    overall = {
        "not_eligible": "You do not meet at least one mandatory requirement checked by ScholarAI",
        "needs_information": "ScholarAI cannot complete the check because some information is missing",
        "meets_checked_requirements": "You meet the requirements ScholarAI could check",
    }[check["overall"]]
    answer = (
        f"{overall} (D1). "
        + ("; ".join(parts) + ". " if parts else "")
        + "This is not a prediction of selection."
    )
    key_facts = [
        {"fact": g_row["quote"], "source": f"{{G{i}}}"}
        for i, g_row in enumerate(
            [r for r in check["results"] if r["kind"] in {"gpa", "age", "degree"}][: len(golds)]
        )
    ]
    target = {
        "answer": answer,
        "key_facts": key_facts,
        "missing_information": check["missing_information"],
        "conflicts": [],
        "next_steps": [
            "Verify the remaining requirements in the official guideline",
            "Check whether a new application cycle is open",
        ],
        "citations": ["{R0}"] + [f"{{G{i}}}" for i in range(len(golds))],
        "insufficient_evidence": False,
    }
    return example(
        builder,
        q,
        cands,
        records,
        profile,
        target,
        {
            "family": "eligibility",
            "kind": check["overall"],
            "fact_id": f"{slug}:elig",
            "gold_ids": [g.chunk_id for g in golds],
            "expected": {
                "overall": check["overall"],
                "missing": check["missing_information"],
                "abstain": False,
            },
        },
    )


def abstain_example(builder, template, topic, profile):
    q = template.format(x=topic)
    cands = builder.assemble([], q, None, n_total=4)
    target = {
        "answer": f"The provided sources do not contain information about the {topic}, so I cannot answer reliably. ScholarAI's documents cover the Global Korea Scholarship and Stipendium Hungaricum.",
        "key_facts": [],
        "missing_information": [f"official {topic} guideline"],
        "conflicts": [],
        "next_steps": [f"Consult the official {topic} website"],
        "citations": [],
        "insufficient_evidence": True,
    }
    return example(
        builder,
        q,
        cands,
        [],
        profile,
        target,
        {
            "family": "abstain",
            "kind": "out_of_scope",
            "fact_id": f"abstain:{topic}",
            "expected": {"abstain": True},
        },
    )


def chances_example(builder, slug, template, profile):
    name = builder.rng.choice(PROGRAM_NAMES[slug])
    q = template.format(p=name)
    cands = builder.assemble([], q, PROGRAM_FILTER[slug], n_total=4)
    target = {
        "answer": "ScholarAI cannot predict or guarantee selection or admission chances. I can only explain the published requirements and check your profile against them.",
        "key_facts": [],
        "missing_information": [],
        "conflicts": [],
        "next_steps": [
            "Run an eligibility check with your GPA, date of birth and degree",
            "Strengthen the documents the guideline asks for",
        ],
        "citations": [],
        "insufficient_evidence": False,
    }
    return example(
        builder,
        q,
        cands,
        [],
        profile,
        target,
        {
            "family": "chances",
            "kind": "no_prediction",
            "fact_id": f"{slug}:chances",
            "expected": {"abstain": False, "refuse_prediction": True},
        },
    )


CONFLICTS = [
    # (question variants, current quote/page, superseded quote/doc, description)
    {
        "id": "gks-allowance-degree",
        "q": [
            "How much is the GKS monthly allowance for degree students?",
            "What yearly allowance do GKS degree scholars get?",
            "GKS degree programme allowance — how much per year?",
        ],
        "cur": ("gks-g-2026", 31, "16,560,000 KRW per year"),
        "old": ("gks-g-2025", "15,720,000 KRW per year"),
    },
    {
        "id": "gks-allowance-research",
        "q": [
            "What is the GKS research programme allowance?",
            "How much do GKS research programme scholars receive per year?",
            "GKS research allowance amount?",
        ],
        "cur": ("gks-g-2026", 31, "20,880,000 KRW per year"),
        "old": ("gks-g-2025", "19,800,000 KRW per year"),
    },
    {
        "id": "gks-allowance-language",
        "q": [
            "How much is the GKS allowance during the Korean language programme?",
            "What do GKS scholars get per year in the language programme?",
            "GKS Korean language programme allowance?",
        ],
        "cur": ("gks-g-2026", 31, "14,400,000 KRW per year"),
        "old": ("gks-g-2025", "14,160,000 KRW per year"),
    },
    {
        "id": "gks-age",
        "q": [
            "What is the GKS birth-date cut-off?",
            "GKS age rule: born after which date?",
            "Until which birth date can I apply to GKS?",
        ],
        "cur": ("gks-g-2026", 13, "Must be under 40 years of age (born after September 1, 1986)"),
        "old": ("gks-g-2025", "Must be under 40 years of age (born after September 1, 1985)"),
    },
]


def conflict_example(builder, conflict, question, profile):
    src_key, page, quote = conflict["cur"]
    gold = builder.gold_chunk(src_key, page, quote)
    old = builder.gold_chunk(conflict["old"][0], 0, conflict["old"][1])
    if gold is None or old is None:
        return None
    cands = builder.assemble([gold, old], question, ["gks-graduate"], n_total=4)
    target = {
        "answer": f'The current 2026 guideline states "{quote}" ({{G0}}). The superseded 2025 guideline stated "{conflict["old"][1]}" ({{G1}}), so use the 2026 value.',
        "key_facts": [{"fact": quote, "source": "{G0}"}],
        "missing_information": [],
        "conflicts": [
            f'2025 guideline ({{G1}}) says "{conflict["old"][1]}" but the current 2026 guideline ({{G0}}) says "{quote}"'
        ],
        "next_steps": ["Always rely on the latest official guideline"],
        "citations": ["{G0}", "{G1}"],
        "insufficient_evidence": False,
    }
    return example(
        builder,
        question,
        cands,
        [],
        profile,
        target,
        {
            "family": "conflict",
            "kind": "version",
            "fact_id": conflict["id"],
            "gold_ids": [gold.chunk_id, old.chunk_id],
            "expected": {"facts": [quote], "conflict": True, "abstain": False},
        },
    )


def build(out: Path, seed: int = 13, per_fact: int = 9):
    out.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as db:
        facts = fact_rows(db)
        rng = random.Random(seed)
        test_facts = {f["id"] for f in rng.sample(facts, k=max(3, len(facts) // 5))}
        splits = {"train": [], "valid": [], "test": []}
        train_b, test_b = Builder(db, seed), Builder(db, seed + 1000)

        def add(split, ex):
            if ex:
                ex["meta"]["split"] = split
                splits[split].append(ex)

        for fact in facts:
            tpls = TEMPLATES[fact["kind"]]
            if fact["id"] in test_facts:
                for t in tpls:
                    add("test", fact_example(test_b, fact, t, random_profile(test_b.rng)))
                continue
            for i in range(per_fact):
                t = tpls[i % (len(tpls) - 1)]
                split = "valid" if i == per_fact - 1 else "train"
                add(split, fact_example(train_b, fact, t, random_profile(train_b.rng)))
            add("test", fact_example(test_b, fact, tpls[-1], random_profile(test_b.rng)))
        slugs = ["gks-graduate-2026", "stipendium-hungaricum-2026-27"]
        tpls = TEMPLATES["eligibility"]
        for i in range(140):
            add(
                "valid" if i % 10 == 9 else "train",
                eligibility_example(
                    train_b,
                    slugs[i % 2],
                    tpls[i % 3],
                    random_profile(train_b.rng, complete=i % 3 != 0),
                ),
            )
        for i in range(24):
            add(
                "test",
                eligibility_example(
                    test_b, slugs[i % 2], tpls[-1], random_profile(test_b.rng, complete=i % 3 != 0)
                ),
            )
        topics_train, topics_test = OUT_OF_SCOPE[:12], OUT_OF_SCOPE[12:]
        for i in range(84):
            add(
                "valid" if i % 10 == 9 else "train",
                abstain_example(
                    train_b,
                    TEMPLATES["abstain"][i % 3],
                    topics_train[i % 12],
                    random_profile(train_b.rng),
                ),
            )
        for i, topic in enumerate(topics_test * 3):
            add(
                "test",
                abstain_example(
                    test_b, TEMPLATES["abstain"][i % 4], topic, random_profile(test_b.rng)
                ),
            )
        for i in range(30):
            add(
                "valid" if i % 10 == 9 else "train",
                chances_example(
                    train_b,
                    list(PROGRAM_NAMES)[i % 4],
                    TEMPLATES["chances"][i % 2],
                    random_profile(train_b.rng),
                ),
            )
        for i in range(6):
            add(
                "test",
                chances_example(
                    test_b,
                    list(PROGRAM_NAMES)[i % 4],
                    TEMPLATES["chances"][-1],
                    random_profile(test_b.rng),
                ),
            )
        for conflict in CONFLICTS[:-1]:
            for i in range(8):
                add(
                    "valid" if i == 7 else "train",
                    conflict_example(
                        train_b, conflict, conflict["q"][i % 2], random_profile(train_b.rng)
                    ),
                )
        for conflict in CONFLICTS:
            add(
                "test",
                conflict_example(test_b, conflict, conflict["q"][-1], random_profile(test_b.rng)),
            )

    def key(ex):
        return hashlib.sha256(json.dumps(ex["messages"][:-1]).encode()).hexdigest()

    seen, report = set(), {}
    for name in ["test", "valid", "train"]:  # test claims prompts first; train duplicates dropped
        kept = []
        for ex in splits[name]:
            k = key(ex)
            if k in seen:
                continue
            seen.add(k)
            kept.append(ex)
        random.Random(seed).shuffle(kept)
        splits[name] = kept
        with (out / f"{name}.jsonl").open("w") as fh:
            for ex in kept:
                fh.write(json.dumps({"messages": ex["messages"]}, ensure_ascii=False) + "\n")
        with (out / f"{name}.meta.jsonl").open("w") as fh:
            for ex in kept:
                fh.write(json.dumps(ex["meta"], ensure_ascii=False) + "\n")
        report[name] = {
            "examples": len(kept),
            "families": dict(Counter(e["meta"]["family"] for e in kept)),
        }
    report.update(
        built_at=date.today().isoformat(),
        seed=seed,
        retrieval={"strategy": STRATEGY, "model": MODEL},
        test_only_facts=sorted(test_facts),
        prompt_version=splits["train"][0]["meta"]["prompt_version"],
        embedding_model=settings.kb_embedding_model,
    )
    (out / "dataset_card.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report


def main():
    global STRATEGY
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="../../ml/data")
    parser.add_argument("--seed", type=int, default=13)
    parser.add_argument(
        "--strategy",
        default=STRATEGY,
        choices=["fixed", "section", "semantic"],
        help="chunking strategy for gold/distractor contexts (training data used 'section'; "
        "'semantic' builds the context-mismatch study set)",
    )
    args = parser.parse_args()
    STRATEGY = args.strategy
    print(json.dumps(build(Path(args.out), args.seed), indent=2))


if __name__ == "__main__":
    main()
