"""Tests for the generative-AI modules. They run without PyTorch/model weights (CI-friendly):
model-dependent pieces are exercised with deterministic fakes, everything else for real."""

import json
import re
from datetime import date

import httpx
import pytest

from app.db.session import SessionLocal
from app.genai import external
from app.genai.chunking import STRATEGIES, ChunkConfig, fixed_chunks, section_chunks
from app.genai.evaluation import _score_sft, retrieval_metrics
from app.genai.generation import build_sources, parse_structured_answer, verify_answer
from app.genai.loaders import LoadedPage, clean_text, strip_repeated_lines
from app.genai.profiles import degree_key, eligibility_profile, to_iso2
from app.genai.retrieval import Candidate, rrf_fuse
from app.genai.rewrite import detect_programs, guard, parse_json_object, rule_rewrite, wants_history
from app.genai.sparse import BM25Index, tokenize
from app.models.knowledge import CatalogFunding, CatalogRequirement, CatalogScholarship


class WordTokenizer:
    """Whitespace tokenizer with the subset of the Hugging Face call signature we use."""

    def __call__(self, text, add_special_tokens=False, return_offsets_mapping=False):
        spans = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
        out = {"input_ids": list(range(len(spans)))}
        if return_offsets_mapping:
            out["offset_mapping"] = spans
        return out


def candidate(cid, source="gks-g-2026", page=1, current=True):
    return Candidate(
        chunk_id=cid,
        text=f"text {cid}",
        context_header="",
        page_start=page,
        page_end=page,
        section="",
        document_id="d",
        source_key=source,
        title="2026 GKS Guidelines",
        institution="NIIED",
        source_url="https://example.org",
        version_label="2026",
        paginated=True,
        is_current=current,
    )


# ------------------------------------------------------------------ document processing
def test_cleaning_removes_repeated_headers_and_dehyphenates():
    pages = [f"GKS 2026 Guidelines\nPage body {i} about scholar-\nships\n{i}" for i in range(1, 6)]
    stripped = strip_repeated_lines(pages)
    assert all("GKS 2026 Guidelines" not in p for p in stripped)
    assert "scholarships" in clean_text("scholar-\nships")


def test_fixed_chunks_respect_window_overlap_and_pages():
    pages = [
        LoadedPage(page=1, text=" ".join(f"w{i}" for i in range(300))),
        LoadedPage(page=2, text=" ".join(f"x{i}" for i in range(100))),
    ]
    cfg = ChunkConfig(strategy="fixed", max_tokens=100, overlap_tokens=20, min_tokens=10)
    chunks = fixed_chunks(pages, WordTokenizer(), cfg)
    assert all(c.token_count <= 100 for c in chunks)
    assert chunks[0].text.split()[-20:] == chunks[1].text.split()[:20]  # overlap preserved
    assert chunks[-1].page_end == 2
    assert any(c.page_start == 1 and c.page_end == 2 for c in chunks)  # crosses the page boundary


def test_section_chunks_keep_headings_and_contextual_header():
    text = (
        "2. Eligibility\n"
        + "Applicants must hold a bachelor's degree. " * 10
        + "\n\n3. Funding\n"
        + "The monthly allowance is 1,000,000 KRW. " * 10
    )
    chunks = section_chunks(
        [LoadedPage(page=4, text=text)], WordTokenizer(), STRATEGIES["section"], "GKS Guidelines"
    )
    sections = {c.section for c in chunks}
    assert {"2. Eligibility", "3. Funding"} <= sections
    assert all(c.context_header.startswith("GKS Guidelines") for c in chunks)
    assert not any("allowance" in c.text and c.section == "2. Eligibility" for c in chunks)


# ------------------------------------------------------------------ sparse retrieval and fusion
def test_bm25_ranks_exact_term_matches_first():
    index = BM25Index.build(
        ["a", "b", "c"],
        [
            "The monthly stipend is 43,700 HUF",
            "Applicants must be under 40",
            "Language: TOPIK level",
        ],
    )
    assert index.search("monthly stipend amount")[0][0] == "a"
    assert index.search("TOPIK")[0][0] == "c"
    assert "43700" in tokenize("43,700 HUF") and "requirement" in tokenize("requirements")


def test_rrf_fusion_rewards_agreement_and_does_not_mutate_inputs():
    dense = [candidate("x"), candidate("y"), candidate("z")]
    sparse = [candidate("y"), candidate("w")]
    fused = rrf_fuse({"dense": dense, "sparse": sparse}, k=4)
    assert fused[0].chunk_id == "y"  # ranked by both lists
    assert abs(fused[0].scores["rrf"] - (1 / 62 + 1 / 61)) < 1e-4
    assert "rrf" not in dense[1].scores  # originals untouched


# ------------------------------------------------------------------ query rewriting
def test_rule_rewrite_expands_without_losing_protected_terms():
    out = rule_rewrite("What is the GPA cutoff for GKS in 2026?")
    assert "2026" in out["rewritten"] and "GKS" in out["rewritten"]
    assert guard("Is the limit 40 years?", "age limit").endswith("40")
    assert detect_programs("stipendium hungaricum PhD stipend") == [
        "stipendium-hungaricum",
        "stipendium-hungaricum-dissertation",
    ]
    assert wants_history("What changed compared with the 2025 guidelines?")
    assert parse_json_object('noise {"a": 1} trailing') == {"a": 1}
    assert parse_json_object("no json here") is None


# ------------------------------------------------------------------ grounded generation checks
def test_verify_answer_flags_invalid_citations_and_unsupported_numbers():
    sources = [{"id": "S1", "text": "The monthly allowance is 1,000,000 KRW."}]
    good = verify_answer(
        {"answer": "The allowance is 1,000,000 KRW per month.", "citations": ["S1"]}, "", sources
    )
    assert good["grounded"] and not good["unsupported_numbers"]
    bad = verify_answer(
        {"answer": "The allowance is 1,500,000 KRW.", "citations": ["S1", "S9"]}, "", sources
    )
    assert bad["invalid_citations"] == ["S9"]
    assert "1500000" in bad["unsupported_numbers"]
    assert not bad["grounded"]


def test_sources_mark_superseded_documents():
    sources = build_sources([candidate("a"), candidate("b", source="gks-g-2025", current=False)])
    assert [s["id"] for s in sources] == ["S1", "S2"]
    assert "superseded" in sources[1]["label"] and sources[1]["source_key"] == "gks-g-2025"


# ------------------------------------------------------------------ evaluation metrics
def test_retrieval_metrics_page_level():
    items = [
        {"source_key": "gks-g-2026", "page_start": 9, "page_end": 9},
        {"source_key": "gks-g-2026", "page_start": 13, "page_end": 14},
        {"source_key": "sh-ba-ma-2026-27", "page_start": 6, "page_end": 6},
    ]
    m = retrieval_metrics(items, [{"source": "gks-g-2026", "pages": [13, 27]}], k=3)
    assert m["hit"] == 1.0 and m["mrr"] == 0.5
    assert m["recall"] == 0.5 and abs(m["precision"] - 1 / 3) < 1e-9
    assert 0 < m["ndcg"] < 1


def test_duplicate_pages_cannot_inflate_ndcg():
    hit = {"source_key": "gks-g-2026", "page_start": 13, "page_end": 13}
    metrics = retrieval_metrics([hit, hit, hit], [{"source": "gks-g-2026", "pages": [13]}], k=3)
    assert metrics["ndcg"] == 1.0
    assert metrics["recall"] == 1.0


def test_scoring_uses_abstention_value_instead_of_field_name():
    answer = {"answer": "The deadline is in March.", "insufficient_evidence": False}
    score = _score_sft(
        answer,
        '{"answer":"The deadline is in March.","insufficient_evidence":false}',
        {"citations": []},
        {"family": "abstain", "expected": {"abstain": True}},
        verify_answer(answer, "", []),
    )
    assert score["abstain_correct"] == 0.0
    assert score["task_success"] == 0.0


def test_malformed_model_fields_do_not_reach_the_structured_view():
    answer = (
        '{"answer":"An answer","key_facts":[],"missing_information":{},'
        '"conflicts":[],"next_steps":[],"citations":[],"insufficient_evidence":false}'
    )
    assert parse_structured_answer(answer) is None


def test_page_reference_does_not_exempt_an_unsupported_claim_number():
    evidence = [{"id": "S1", "text": "CGPA 2.64", "page_start": 13, "page_end": 14}]
    answer = {"answer": "The GPA is 2.64 (S1, p. 13).", "citations": ["S1"]}
    assert verify_answer(answer, "", evidence)["unsupported_numbers"] == []
    answer["answer"] += " There are 13 awards."
    assert verify_answer(answer, "", evidence)["unsupported_numbers"] == ["13"]


# ------------------------------------------------------------------ profile mapping & eligibility
def test_profile_mapping_only_uses_rule_fields():
    mapped = eligibility_profile(
        {
            "full_name": "Private Name",
            "nationality": "Türkiye",
            "degree": "Bachelor of Science",
            "gpa": 3.4,
            "gpa_scale": 4,
            "date_of_birth": "2001-02-03",
            "english_test": "TOEFL",
            "english_score": 95,
        }
    )
    assert "full_name" not in mapped
    assert mapped["nationality"] == "TR" and mapped["highest_degree"] == "bachelor"
    assert mapped["languages"] == {"toefl": 95}
    assert to_iso2("eg") == "EG" and to_iso2("Atlantis") is None
    assert degree_key("PhD") == "doctoral" and degree_key("MSc") == "master"


def seed_scholarship(db, slug="test-gks"):
    s = CatalogScholarship(
        slug=slug,
        name="Test GKS",
        provider="NIIED",
        host_country="KR",
        degree_levels=["master", "doctoral"],
        cycle="2026",
        application_deadline=date(2020, 3, 1),
        official_url="https://example.org",
        source_key="gks-g-2026",
        summary="Test",
        eligible_nationalities=["TR"],
        last_verified_at=date(2026, 12, 5),
    )
    db.add(s)
    db.flush()
    rules = [
        dict(kind="age", label="Under 40", operator=">", value_text="1986-09-01", source_page=13),
        dict(
            kind="gpa",
            label="CGPA ≥ 2.64/4.0",
            operator=">=",
            value_num=2.64,
            scale=4,
            source_page=13,
        ),
        dict(kind="gpa", label="Top 20%", operator=">=", value_num=80, scale=100, source_page=13),
        dict(
            kind="degree",
            label="Bachelor's for master's",
            degree_level="master",
            value_text="bachelor",
            source_page=13,
        ),
        dict(kind="nationality", label="Partner countries", source_page=7),
    ]
    for r in rules:
        db.add(CatalogRequirement(scholarship_id=s.id, source_quote="quoted text", **r))
    db.commit()
    return s


def test_eligibility_is_deterministic_and_never_assumes_missing_data():
    from app.genai.catalog import check_eligibility

    with SessionLocal() as db:
        s = seed_scholarship(db)
        empty = check_eligibility(db, s, {}, "master")
        assert empty["overall"] == "needs_information"
        assert {"date of birth", "cumulative GPA and its scale"} <= set(
            empty["missing_information"]
        )
        ok = check_eligibility(
            db,
            s,
            {
                "birth_date": "2000-01-01",
                "gpa": 3.1,
                "gpa_scale": 4,
                "highest_degree": "bachelor",
                "nationality": "TR",
            },
            "master",
        )
        assert ok["overall"] == "meets_checked_requirements"
        low = check_eligibility(
            db,
            s,
            {
                "birth_date": "1980-01-01",
                "gpa": 2.0,
                "gpa_scale": 4,
                "highest_degree": "bachelor",
                "nationality": "TR",
            },
            "master",
        )
        assert low["overall"] == "not_eligible" and low["summary"]["not_met"] == 2
        unlisted = check_eligibility(db, s, {"nationality": "BR"}, "master")
        nat = next(r for r in unlisted["results"] if r["kind"] == "nationality")
        assert nat["status"] == "unknown"  # partial list: absence is never "not met"
        assert "guarantee" in ok["disclaimer"]


# ------------------------------------------------------------------ external APIs (mocked HTTP)
def test_external_api_cache_and_stale_fallback(monkeypatch):
    calls = {"n": 0}

    def fake_get(url, params=None, **kwargs):
        calls["n"] += 1
        request = httpx.Request("GET", url)
        if calls["n"] == 1:
            return httpx.Response(
                200,
                json={"base": "KRW", "date": "2026-12-04", "rates": {"TRY": 0.0386}},
                request=request,
            )
        return httpx.Response(503, request=request)

    monkeypatch.setattr(external.httpx, "get", fake_get)
    monkeypatch.setattr(external.time, "sleep", lambda s: None)
    with SessionLocal() as db:
        first = external.convert(db, 1_000_000, "KRW", ["TRY"])
        assert first["cache"] == "miss" and first["converted"]["TRY"] == 38600.0
        assert external.fx_rates(db, "KRW", ["TRY"])["cache"] == "hit"
        from app.models.knowledge import ExternalApiCache

        row = db.query(ExternalApiCache).one()
        row.expires_at = row.fetched_at  # force expiry
        db.commit()
        stale = external.fx_rates(db, "KRW", ["TRY"])
        assert stale["stale"] is True and stale["data"]["rates"]["TRY"] == 0.0386
        with pytest.raises(external.ExternalApiError):
            external.fx_rates(db, "KRW", ["XYZ"])


# ------------------------------------------------------------------ API routes
def test_catalog_filters_use_recorded_funding_and_nationality(signed_in):
    with SessionLocal() as db:
        scholarship = seed_scholarship(db)
        db.add(
            CatalogFunding(
                scholarship_id=scholarship.id,
                item="Monthly allowance",
                degree_level="master",
                period="month",
                source_page=31,
                source_quote="official allowance",
            )
        )
        db.commit()

    search = "/api/catalog/scholarships"
    found = signed_in.get(
        search,
        params={
            "funding": "stipend",
            "degree": "master",
            "nationality": "TR",
            "verified_nationality": "true",
        },
    )
    assert [item["slug"] for item in found.json()["items"]] == ["test-gks"]
    assert signed_in.get(search, params={"funding": "housing"}).json()["count"] == 0
    assert (
        signed_in.get(
            search,
            params={
                "nationality": "BR",
                "verified_nationality": "true",
            },
        ).json()["count"]
        == 0
    )
    assert signed_in.get(search, params={"nationality": "BR"}).json()["count"] == 1


def test_catalog_tracker_routes_and_user_isolation(signed_in, client):
    with SessionLocal() as db:
        seed_scholarship(db)
    items = signed_in.get("/api/catalog/scholarships?nationality=BR").json()["items"]
    assert items[0]["nationality_check"] == "check_official_list" and items[0]["status"] == "Closed"
    detail = signed_in.get("/api/catalog/scholarships/test-gks").json()
    assert detail["requirements"][0]["quote"] == "quoted text"
    r = signed_in.put(
        "/api/tracker/test-gks", json={"status": "Preparing", "checklist": {"CV": True}}
    )
    assert r.status_code == 200
    assert [i["slug"] for i in signed_in.get("/api/tracker").json()["items"]] == ["test-gks"]
    assert signed_in.put("/api/tracker/test-gks", json={"status": "Hacked"}).status_code == 422
    elig = signed_in.post(
        "/api/catalog/scholarships/test-gks/eligibility",
        json={"use_profile": False, "level": "master", "overrides": {"gpa": 3.0, "gpa_scale": 4}},
    )
    assert elig.status_code == 200 and elig.json()["overall"] == "needs_information"
    bad = signed_in.post(
        "/api/catalog/scholarships/test-gks/eligibility",
        json={"use_profile": False, "overrides": {"birth_date": "not-a-date"}},
    )
    assert bad.status_code == 422

    client.cookies.clear()
    other = client.post(
        "/api/auth/register",
        json={"name": "Other", "email": "other@example.com", "password": "StrongPassword!2027"},
    )
    client.headers["x-csrf-token"] = other.json()["csrf_token"]
    assert client.get("/api/tracker").json()["items"] == []


def test_lab_requires_admin_and_assistant_persists_owned_traces(signed_in, monkeypatch):
    assert signed_in.get("/api/lab/health").status_code == 403

    def fake_run(db, question, cfg, profile):
        return {
            "question": question,
            "config": {"prompt": cfg.prompt},
            "timings_ms": {},
            "selected_context": [
                {"id": "S1", "type": "document", "label": "GKS, p. 13", "text": "age under 40"}
            ],
            "generation": {
                "answer": "Applicants must be under 40 [S1].",
                "parsed": None,
                "checks": {"citations": ["S1"]},
            },
            "latency_ms": 12,
        }

    import app.api.genai as routes

    monkeypatch.setattr(routes, "run", fake_run)
    r = signed_in.post("/api/assistant/ask", json={"question": "What is the GKS age limit?"})
    assert r.status_code == 200 and r.json()["evidence"][0]["id"] == "S1"
    assert signed_in.get("/api/assistant/history").json()["items"][0]["question"].startswith("What")
    too_long = signed_in.post("/api/assistant/ask", json={"question": "x" * 700})
    assert too_long.status_code == 422


def test_cycle_status_open_closed_upcoming_unknown():
    from datetime import date
    from types import SimpleNamespace

    from app.genai.catalog import cycle_status

    def s(opens, deadline):
        return SimpleNamespace(application_opens=opens, application_deadline=deadline, cycle="2026")

    today = date(2026, 12, 5)
    assert cycle_status(s(None, date(2026, 1, 15)), today)["status"] == "Closed"
    assert cycle_status(s(date(2027, 2, 1), date(2027, 2, 20)), today)["status"] == "Upcoming"
    open_ = cycle_status(s(date(2026, 12, 1), date(2026, 12, 15)), today)
    assert open_["status"] == "Open" and open_["days_left"] == 10
    # The deadline day itself is still open; the day after is closed.
    assert cycle_status(s(None, today), today)["status"] == "Open"
    assert cycle_status(s(None, date(2026, 12, 4)), today)["status"] == "Closed"
    assert cycle_status(s(None, None), today)["status"] == "Unknown"


def test_opportunity_watch_never_declares_open_without_dates():
    from app.genai import opportunities as ow

    data = ow.list_opportunities(today=date(2026, 12, 5))
    assert data["version"] and data["count"] >= 1
    for row in data["items"]:
        assert row["evidence_url"].startswith("https://")
        assert row["evidence_quote"]
        if row["status"] == "Open":
            assert row["opens"] and row["deadline"]
    base = {
        "id": "x",
        "programme": "p",
        "cycle": "2027",
        "provider": "p",
        "host_country": "HU",
        "official_url": "https://example.org/a",
        "evidence_url": "https://example.org/b",
        "evidence_quote": "q",
        "last_verified": date(2026, 12, 5),
    }
    with pytest.raises(ValueError):
        ow.validate({"opportunities": [{**base, "declared_status": "Open"}]})
    with pytest.raises(ValueError):
        ow.validate(
            {
                "opportunities": [
                    {
                        **base,
                        "declared_status": "Upcoming",
                        "evidence_url": "https://blog.example.com/x",
                    }
                ]
            }
        )
    o = {
        **base,
        "declared_status": "Upcoming",
        "opens": date(2027, 1, 10),
        "deadline": date(2027, 2, 20),
    }
    assert ow.status(o, date(2026, 12, 5))["status"] == "Upcoming"
    assert ow.status(o, date(2027, 1, 15))["status"] == "Open"
    assert ow.status(o, date(2027, 3, 1))["status"] == "Closed"
    assert ow.status({**base, "declared_status": "Unknown"}, date(2027, 3, 1))["stale"] is True


def test_task_family_routing_signals():
    from app.genai.routing import route, task_family

    assert task_family("What are my chances of getting GKS?") == "chances"
    assert task_family("Am I eligible for Stipendium Hungaricum?") == "eligibility"
    assert task_family("What is the Chevening stipend?") == "out_of_scope_risk"
    assert task_family("Did the GKS allowance change since 2025?") == "conflict"
    assert task_family("What is the GKS age limit?") == "fact"
    assert route("What is the GKS age limit?")[0] in {"base", "finetuned"}


def test_generated_verdict_is_checked_against_rule_engine():
    from app.genai.generation import verdict_conflict

    # The two contradictions observed in browser acceptance (6 Dec 2026).
    assert verdict_conflict(
        "You are eligible to apply for the GKS 2026 as a master's applicant (S5).",
        "needs_information",
    )
    assert verdict_conflict(
        "You do not meet at least one mandatory requirement checked by ScholarAI (D2).",
        "needs_information",
    )
    assert verdict_conflict("You are eligible for this programme.", "not_eligible")
    assert verdict_conflict(
        "You are not eligible: the age rule fails.", "meets_checked_requirements"
    )
    # Consistent or non-committal narratives are not flagged.
    assert not verdict_conflict(
        "You are not eligible because the age rule is not met (D2).", "not_eligible"
    )
    assert not verdict_conflict(
        "More information is needed: your nationality is unknown (D2).", "needs_information"
    )
    assert not verdict_conflict(
        "The checked requirements are met (D2); this is not a prediction.",
        "meets_checked_requirements",
    )
    assert not verdict_conflict("The minimum GPA is 2.64/4.0 (S2).", "needs_information")
    assert verdict_conflict("anything", None) is None


def test_lab_eval_lists_every_committed_experiment_and_skips_provenance_files():
    from app.api.genai import lab_eval

    names = {item["experiment"] for item in lab_eval(user=None)["items"]}
    assert {
        "e3_advanced_rag_retrieval",
        "e8b_model_configs_dev",
        "e8c_model_configs_heldout",
    } <= names
    assert not any("manifest" in n for n in names)


def test_llamacpp_backend_sends_finetuned_requests_to_the_fused_model_server(monkeypatch):
    from app.genai import llm

    calls = []

    def fake_post(url, json, timeout):
        calls.append((url, json))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "{}"}}], "usage": {"prompt_tokens": 3}},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    monkeypatch.setattr(llm.settings, "llm_backend", "llamacpp")
    monkeypatch.setattr(llm.settings, "llm_local_url", "http://llm-base:8080/v1")
    monkeypatch.setattr(llm.settings, "llm_finetuned_url", "http://llm-finetuned:8080/v1")
    messages = [{"role": "user", "content": "q"}]

    base = llm.generate(messages, variant="base")
    tuned = llm.generate(messages, variant="finetuned")

    assert calls[0][0] == "http://llm-base:8080/v1/chat/completions"
    assert calls[1][0] == "http://llm-finetuned:8080/v1/chat/completions"
    assert all("adapters" not in body for _, body in calls)
    assert base.info()["provider"].startswith("llama.cpp") and base.adapter is None
    assert tuned.adapter == llm.settings.llm_finetuned_label


def test_llamacpp_backend_reports_finetuned_unavailable_without_its_server(monkeypatch):
    from app.genai import llm

    monkeypatch.setattr(llm.settings, "llm_backend", "llamacpp")
    monkeypatch.setattr(llm.settings, "llm_finetuned_url", "")
    with pytest.raises(llm.LLMUnavailable):
        llm.generate([{"role": "user", "content": "q"}], variant="finetuned")


def _browser_backend(monkeypatch):
    from app.genai import llm

    monkeypatch.setattr(llm.settings, "llm_backend", "browser")
    monkeypatch.setattr(llm.settings, "webllm_base_url", "https://example.test/base")
    monkeypatch.setattr(llm.settings, "webllm_finetuned_url", "https://example.test/ft")
    return llm


def test_browser_backend_returns_requests_then_verifies_the_client_output(signed_in, monkeypatch):
    llm_settings = _browser_backend(monkeypatch).settings
    import app.api.genai as routes
    from app.genai.generation import generate_answer
    from app.genai.llm import LLMUnavailable

    sources = [{"id": "S1", "type": "document", "label": "GKS, p. 13", "text": "age under 40"}]

    def fake_run(db, question, cfg, profile):
        try:
            generation = generate_answer(question, sources, "advanced", cfg.model_variant)
        except LLMUnavailable as exc:
            generation = {"error": str(exc), "answer": None}
        return {
            "question": question,
            "config": {"prompt": cfg.prompt},
            "timings_ms": {},
            "selected_context": sources,
            "generation": generation,
            "latency_ms": 5,
        }

    monkeypatch.setattr(routes, "run", fake_run)
    body = {"question": "What is the GKS age limit?", "model_variant": "finetuned"}
    first = signed_in.post("/api/assistant/ask", json=body).json()
    assert first["status"] == "generation_required" and len(first["requests"]) == 1
    request = first["requests"][0]
    assert request["variant"] == "finetuned" and request["model"]["url"].endswith("/ft")
    assert request["messages"][-1]["content"].count("age under 40") == 1
    # nothing is persisted for an incomplete round
    assert signed_in.get("/api/assistant/history").json()["items"] == []

    answer = json.dumps(
        {
            "answer": "Applicants must be under 40.",
            "key_facts": [{"fact": "Under 40", "source": "S1"}],
            "missing_information": [],
            "conflicts": [],
            "next_steps": [],
            "citations": ["S1", "S9"],
            "insufficient_evidence": False,
        }
    )
    wrong = {"key": "0" * 64, "text": answer}
    still = signed_in.post("/api/assistant/ask", json={**body, "generations": [wrong]}).json()
    assert still["status"] == "generation_required"  # an output for another prompt is ignored

    done = signed_in.post(
        "/api/assistant/ask",
        json={
            **body,
            "generations": [
                {"key": request["key"], "text": answer, "runtime": {"latency_ms": 900}}
            ],
        },
    ).json()
    assert done["answer"] == "Applicants must be under 40."
    assert done["checks"]["invalid_citations"] == ["S9"]  # verified on the server as before
    assert done["model"]["runtime"]["generated_on"] == "client"
    assert done["model"]["provider"].startswith("WebLLM")
    # the label names the model the browser ran, not the local MLX model
    assert done["model"]["model"] == llm_settings.webllm_finetuned_id
    assert len(signed_in.get("/api/assistant/history").json()["items"]) == 1


def test_browser_backend_runs_a_pending_rewrite_before_the_answer(monkeypatch):
    llm = _browser_backend(monkeypatch)
    with llm.client_generation(None) as session:
        for purpose in ("rewrite", "answer"):
            with pytest.raises(llm.ClientGenerationRequired):
                llm.generate([{"role": "user", "content": purpose}], purpose=purpose)
    assert [r["purpose"] for r in session.required()] == ["rewrite"]


def test_browser_backend_keys_bind_model_prompt_and_decoding(monkeypatch):
    llm = _browser_backend(monkeypatch)
    msgs = [{"role": "user", "content": "q"}]
    keys = {
        llm.generation_key("base", msgs, 600, 0.0),
        llm.generation_key("finetuned", msgs, 600, 0.0),
        llm.generation_key("base", msgs, 160, 0.0),
        llm.generation_key("base", [{"role": "user", "content": "q2"}], 600, 0.0),
    }
    assert len(keys) == 4
    assert llm.model_status()["runs_in_browser"] is True


def test_browser_model_name_is_the_published_repository(monkeypatch):
    llm = _browser_backend(monkeypatch)
    url = "https://huggingface.co/owner/model-q4f16_1-MLC/resolve/0123abcd/"
    monkeypatch.setattr(llm.settings, "webllm_base_url", url)
    assert llm.browser_model_name("base") == "owner/model-q4f16_1-MLC"
    assert llm.model_status()["base_model"] == "owner/model-q4f16_1-MLC"
    # non-Hugging Face hosting falls back to the WebLLM model id
    assert llm.browser_model_name("finetuned") == llm.settings.webllm_finetuned_id
