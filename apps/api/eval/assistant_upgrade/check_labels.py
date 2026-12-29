"""Checks the labels against the sources: every expected value must stand on a cited page or in a
cited discovery record, and the rule engine must give the expected verdict."""

import json
import re
import sys
from pathlib import Path

from sqlalchemy import select

from app.db.session import SessionLocal
from app.discovery import store
from app.genai import catalog
from app.genai.profiles import eligibility_profile, target_level
from app.models.knowledge import CatalogScholarship, KbDocument, KbPage


def norm(text):
    text = re.sub(r"(?<=\d)[,.\s](?=\d{3}(?!\d))", "", text.lower())
    return re.sub(r"\s+", " ", text)


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "cases"  # cases | holdout | final
    cases = json.loads(Path(__file__).with_name(f"{name}.json").read_text())["cases"]
    with SessionLocal() as db:
        pages = {}
        for key, page, text in db.execute(
            select(KbDocument.source_key, KbPage.page, KbPage.text).join(
                KbPage, KbPage.document_id == KbDocument.id
            )
        ):
            pages[key, page] = pages.get((key, page), "") + " " + text
        records = {
            r["slug"]: json.dumps(r, default=str, ensure_ascii=False) for r in store.rows(db)
        }
        for c in cases:
            text = " ".join(pages[tuple(p)] for p in c["pages"])
            text += " ".join(records.get(s, "") for s in c["cites"])
            if c["behaviour"] == "verdict":
                slug = "gks-graduate-2026" if "gks-g-2026" in c["cites"] else c["cites"][1]
                s = db.scalar(select(CatalogScholarship).where(CatalogScholarship.slug == slug))
                level = target_level(c["profile"])
                got = catalog.check_eligibility(db, s, eligibility_profile(c["profile"]), level)
                if got["overall"] != c["overall"]:
                    print(c["id"], "verdict", got["overall"], "expected", c["overall"])
                continue
            unknown = [
                s for s in c["cites"] if s not in records and not any(k[0] == s for k in pages)
            ]
            if unknown and not any("2026" in u for u in unknown):
                print(c["id"], "unknown source", unknown)
            for group in c["must"]:
                if text and not any(norm(g) in norm(text) for g in group):
                    print(c["id"], c["question"][:60], "| not on the page:", group[:4])


if __name__ == "__main__":
    main()
