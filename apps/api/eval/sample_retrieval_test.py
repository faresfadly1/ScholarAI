import random, re, yaml, json
from app.db.session import SessionLocal
from app.models.knowledge import KbDocument, KbPage
cases = yaml.safe_load(open("eval/questions.yaml"))["cases"]
used = {(r["source"], p) for c in cases for r in c["relevant"] for p in r["pages"]}
db = SessionLocal()
pool = []
for d, p in db.query(KbDocument, KbPage).join(KbPage, KbPage.document_id == KbDocument.id):
    t = p.text
    latin = len(re.findall(r"[A-Za-z]", t)); hangul = len(re.findall(r"[가-힣]", t))
    if p.is_meaningful and len(t) >= 600 and latin > 4 * hangul and (d.source_key, p.page) not in used:
        pool.append((d.source_key, p.page))
pool.sort()
rng = random.Random(20261205)
sample = sorted(rng.sample(pool, 32))
print(len(pool), "eligible pages;", len(used), "pages excluded (used by the 56-case set)")
json.dump(sample, open("eval/retrieval_test_sample.json", "w"))
print(sample)
