"""The student-facing assistant: understanding, evidence rules, rewriting checks and conversations."""

import json
from datetime import date

import pytest

from app.api import assistant as api
from app.assistant import writer
from app.assistant.engine import compose
from app.assistant.texts import t
from app.assistant.understand import detect_language, understand
from app.db.session import SessionLocal
from app.genai.external import ExternalApiError
from app.models.discovery import DiscoveryScholarship
from app.models.knowledge import CatalogRequirement, CatalogScholarship

TODAY = date(2026, 12, 29)


def add(slug, name, levels, deadline=None, **data):
    record = {
        "countries": ["HU"], "degree_levels": levels, "fields": [], "funding_type": "full",
        "cycle": "2027/28", "official_url": f"https://example.org/{slug}", "declared_status": "Unknown",
        "eligibility": [], "summary": name, "provider": "Example",
        "evidence": [
            {"supports": "deadline", "quote": f"Deadline for {name}: {deadline}", "url": f"https://example.org/{slug}"},
            {"supports": "funding", "quote": f"{name} covers tuition.", "url": f"https://example.org/{slug}"},
        ],
        **data,
    }  # fmt: skip
    with SessionLocal() as db:
        db.add(
            DiscoveryScholarship(
                slug=slug,
                dedupe_key=slug,
                source_key=data.get("source_key", "official"),
                name=name,
                data=record,
                deadline=deadline,
                last_verified=TODAY,
            )  # fmt: skip
        )
        db.commit()


@pytest.fixture
def records(database):
    add("stipendium-hungaricum-2027-28", "Stipendium Hungaricum (bachelor's, master's)",
        ["bachelor", "master"], date(2027, 2, 1), declared_status="Open")  # fmt: skip
    add("stipendium-hungaricum-phd-2027-28", "Stipendium Hungaricum Doctoral Scholarship",
        ["doctoral"], date(2027, 2, 15), declared_status="Open")  # fmt: skip
    add("radboud-2027", "Radboud Scholarship Programme", ["master"], None, countries=["NL"])


@pytest.fixture
def gks(records):
    """The real 2026 rules that matter here: a closed call with a graduation cut-off."""
    with SessionLocal() as db:
        row = CatalogScholarship(
            slug="gks-graduate-2026", name="Global Korea Scholarship (GKS)", provider="NIIED",
            host_country="KR", degree_levels=["master"], cycle="2026",
            application_deadline=date(2026, 3, 1), official_url="https://example.org/gks",
            source_key="gks-g-2026", summary="", last_verified_at=TODAY,
        )  # fmt: skip
        db.add(row)
        db.flush()
        for rule in (
            {"kind": "graduation", "label": "Degree by 31 July 2026", "operator": "<=",
             "value_text": "2026-07-31"},
            {"kind": "gpa", "label": "CGPA at least 2.64", "operator": ">=", "value_num": 2.64,
             "scale": 4},
        ):  # fmt: skip
            db.add(
                CatalogRequirement(scholarship_id=row.id, source_page=12, source_quote="q", **rule)
            )
        db.commit()


def ask(question, **kw):
    with SessionLocal() as db:
        return compose(db, question, today=TODAY, **kw)


@pytest.mark.parametrize(
    "question,lang",
    [
        ("When is the deadline?", "en"),
        ("ما هو الموعد النهائي؟", "ar"),
        ("Son başvuru tarihi ne zaman?", "tr"),
        ("Bu burs ne kadar veriyor", "tr"),
        ("موعد منحة KTH؟", "ar"),
    ],
)
def test_language(question, lang):
    assert detect_language(question) == lang


def test_stipendium_is_not_a_question_about_the_stipend():
    assert understand("When does Stipendium Hungaricum close?", []).topics == ["deadline"]


def test_master_question_never_cites_the_doctoral_record(records):
    out = ask("When is the Stipendium Hungaricum master's deadline?")
    assert "1 February 2027" in out["text"] and "15 February" not in out["text"]
    assert {s["key"] for s in out["sources"]} == {"discovery:stipendium-hungaricum-2027-28"}


def test_doctoral_question_never_cites_the_master_record(records):
    out = ask("ما هو الموعد النهائي للدكتوراه في منحة ستيبنديوم هنغاريكوم؟")
    assert out["lang"] == "ar" and "15 فبراير 2027" in out["text"]
    assert {s["key"] for s in out["sources"]} == {"discovery:stipendium-hungaricum-phd-2027-28"}


def test_unknown_date_is_said_to_be_unknown(records):
    out = ask("When does the Radboud scholarship close?")
    assert "No confirmed dates" in out["text"]


@pytest.mark.parametrize(
    "question,kind",
    [
        ("What is the deadline?", "clarify"),
        ("Will I be accepted?", "refuse"),
        ("Am I guaranteed a scholarship?", "refuse"),
        ("Write a poem about rain", "none"),
        ("What does the Imaginary Moon Scholarship pay?", "none"),
        ("hello", "greeting"),
    ],
)
def test_behaviour(records, question, kind):
    assert ask(question)["kind"] == kind


def test_follow_up_keeps_the_scholarship(records):
    first = ask("When is the Stipendium Hungaricum master's deadline?")
    second = ask("And for a PhD?", context=first["context"])
    assert "15 February 2027" in second["text"]


def test_expired_call_is_never_open(records):
    with SessionLocal() as db:
        out = compose(db, "Is Stipendium Hungaricum master's open?", today=date(2027, 3, 1))
    assert "is closed" in out["text"]


ANSWER = {
    "lang": "en",
    "text": "**X** is open until **1 February 2027** [1]. It pays 43,700 HUF per month [2].",
    "sources": [{"n": 1, "quote": "Deadline: 1 February 2027"}, {"n": 2, "quote": "HUF 43,700"}],
}


@pytest.mark.parametrize(
    "text,ok",
    [
        ("X closes on 1 February 2027 [1] and pays 43,700 HUF a month [2].", True),
        ("X closes on 1 February 2027 [1] and pays 43700 HUF a month [2].", True),
        ("X closes on 2 February 2027 [1].", False),
        ("X pays 900 EUR each month to every student [2].", False),
        ("X closes on 1 February 2027 and pays 43,700 HUF.", False),
        ("X closes on 1 February 2027 [3].", False),
        ("You will get this scholarship, it closes 1 February 2027 [1].", False),
        ("See https://evil.example for 1 February 2027 [1].", False),
        ("الموعد النهائي هو 1 فبراير 2027 [1].", False),
    ],
)
def test_rewrites_are_checked(text, ok):
    assert (writer.problems(text, ANSWER) == []) is ok


def test_a_rewrite_may_not_hide_an_unmet_rule():
    answer = {**ANSWER, "text": ANSWER["text"] + " **Not met**: GPA [1]"}
    assert "drops an unmet rule" in writer.problems("X closes on 1 February 2027 [1].", answer)


def events(response):
    out = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        out.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


def chat(client, question, **body):
    response = client.post("/api/assistant/chat", json={"question": question, **body})
    assert response.status_code == 200, response.text
    return events(response)


def test_conversation_is_stored_continued_and_deleted(signed_in, records):
    first = chat(signed_in, "When is the Stipendium Hungaricum master's deadline?")
    assert [name for name, _ in first] == ["status", "answer", "done"]
    cid = first[-1][1]["conversation_id"]
    second = chat(signed_in, "And for a PhD?", conversation_id=cid)
    assert "15 February 2027" in second[1][1]["text"]
    detail = signed_in.get(f"/api/assistant/conversations/{cid}").json()
    assert len(detail["messages"]) == 2
    assert signed_in.get("/api/assistant/conversations").json()["items"][0]["messages"] == 2
    assert signed_in.delete(f"/api/assistant/conversations/{cid}").status_code == 200
    assert signed_in.get(f"/api/assistant/conversations/{cid}").status_code == 404
    assert signed_in.get("/api/assistant/conversations").json()["items"] == []


def test_other_students_cannot_read_or_delete(signed_in, records):
    cid = chat(signed_in, "When does the Radboud scholarship close?")[-1][1]["conversation_id"]
    signed_in.post("/api/auth/logout")
    other = signed_in.post(
        "/api/auth/register",
        json={"name": "Other", "email": "other@example.com", "password": "StrongPassword!2027"},
    )
    signed_in.headers["x-csrf-token"] = other.json()["csrf_token"]
    assert signed_in.get(f"/api/assistant/conversations/{cid}").status_code == 404
    assert signed_in.delete(f"/api/assistant/conversations/{cid}").status_code == 404
    assert (
        signed_in.post(
            "/api/assistant/chat", json={"question": "And now?", "conversation_id": cid}
        ).status_code
        == 404
    )


def test_account_export_and_deletion_include_conversations(signed_in, records):
    chat(signed_in, "When does the Radboud scholarship close?")
    export = signed_in.get("/api/account/export").json()
    assert len(export["assistant_messages"]) == 1
    assert signed_in.delete("/api/account").status_code == 200
    from sqlalchemy import func, select

    from app.models.assistant import AssistantConversation, AssistantMessage

    with SessionLocal() as db:
        for model in (AssistantConversation, AssistantMessage):
            assert db.scalar(select(func.count()).select_from(model)) == 0


QUESTION = "When is the Stipendium Hungaricum master's deadline?"


def test_device_draft_is_checked_against_stored_evidence(signed_in, records):
    done = chat(signed_in, QUESTION, writer="device")[-1][1]
    assert done["rewrite"][0]["role"] == "system"
    bad = signed_in.post(
        "/api/assistant/drafts",
        json={"message_id": done["message_id"], "text": "It closes on 5 May 2027 [1]."},
    )
    assert bad.json() == {"accepted": False}
    good = signed_in.post(
        "/api/assistant/drafts",
        json={"message_id": done["message_id"], "text": "It closes on 1 February 2027 [1]."},
    )
    assert good.json()["accepted"] and good.json()["answer"]["mode"] == "device"


def test_demo_account_is_not_stored(signed_in, records, monkeypatch):
    monkeypatch.setattr(api, "DEMO_EMAIL", "student@example.com")
    assert "conversation_id" not in chat(signed_in, QUESTION)[-1][1]
    assert signed_in.get("/api/assistant/conversations").json()["items"] == []


def test_sign_in_is_required(client):
    assert client.post("/api/assistant/chat", json={"question": "hello"}).status_code == 401
    assert client.get("/api/assistant/conversations").status_code == 401


def test_a_closed_call_date_does_not_rule_out_the_next_one(gks):
    profile, level = (
        {"gpa": 3.6, "gpa_scale": 4, "expected_graduation": date(2027, 6, 1), "degree": "bachelor"},
        "master",
    )
    out = ask("Am I eligible for the GKS master's?", profile=profile, target_level=level)
    assert "does not rule you out" in out["text"] and out["used_profile"]
    assert not ask("What is the GKS deadline?", profile=profile)["used_profile"]


@pytest.mark.parametrize(
    "question", ["Fulbright scholarship deadline?", "What is the Fulbright deadline?"]
)
def test_a_named_scholarship_without_a_record_is_said_to_be_unknown(records, question):
    out = ask(question)
    assert out["kind"] == "none" and "Fulbright" in out["text"] and not out["sources"]


@pytest.mark.parametrize(
    "question", ["When is the deadline?", "Which scholarship deadline is next?"]
)
def test_ordinary_capitals_are_not_names(records, question):
    assert "no verified record" not in ask(question)["text"]


@pytest.mark.parametrize(
    "question",
    ["Scholarships for Egyptian students", "I have a 2.5 GPA, which scholarships can I get?"],
)
def test_a_list_says_which_conditions_it_did_not_check(records, question):
    out = ask(question)
    assert out["kind"] == "list" and "does not check grade or nationality" in out["text"]


def test_questions_that_only_look_like_others(gks, monkeypatch):
    # The search in the official texts needs the ML packages, which the CI job does not install.
    monkeypatch.setattr("app.assistant.engine.passages", lambda *a, **k: [])
    fee = ask("Is there an application fee for GKS?")
    assert "Tuition" not in fee["text"]
    assert ask("Can I apply to two scholarships at the same time?")["kind"] != "list"


def test_programmes_are_not_counted_as_scholarships(records):
    add("some-programme", "Some Erasmus Mundus Master", ["master"], date(2027, 1, 9),
        source_key="erasmus_mundus", declared_status="Open")  # fmt: skip
    out = ask("Which fully funded master's scholarships are open now?")
    assert "degree programmes" in out["text"]
    assert "Some Erasmus" not in out["text"] and "Stipendium" in out["text"]


def test_document_facts_fill_and_outrank_the_typed_profile():
    from app.assistant.student import with_document_facts
    from app.genai.profiles import eligibility_profile

    typed = {"gpa": 3.9, "gpa_scale": 4, "nationality": "Egyptian"}
    data = with_document_facts(typed, [("gpa", 3.1), ("gpa_scale", 4), ("ielts", 6.5)])
    profile = eligibility_profile(data)
    assert profile["gpa"] == 3.1 and profile["nationality"] == "EG"
    assert profile["languages"] == {"ielts": 6.5}
    # A grade without its scale cannot be compared, so the typed pair stays.
    assert with_document_facts(typed, [("gpa", 85)])["gpa"] == 3.9


def test_a_rewrite_gets_its_sources_and_may_not_drop_an_amount():
    from app.assistant import writer

    answer = {
        "lang": "en",
        "text": "Example Award, 2026 call:\n- Stipend: 43,700 HUF per month [1]\n"
        "- Housing: 40,000 HUF per month [2]\n\nThis call is closed.",
        "sources": [{"n": 1, "quote": "43,700 HUF"}, {"n": 2, "quote": "40,000 HUF"}],
    }
    good = writer.finish("It pays 43,700 HUF a month. Housing adds 40,000 HUF a month.", answer)
    assert "month [1]." in good and "month [2]." in good and good.endswith("This call is closed.")
    assert writer.problems(good, answer) == []
    vague = writer.finish("It pays HUF 43,700 a month and covers housing costs.", answer)
    assert any("leaves out" in p for p in writer.problems(vague, answer))
    invented = writer.finish("It pays 43,700 HUF and 40,000 HUF, plus 900 EUR.", answer)
    assert any("not in the evidence" in p for p in writer.problems(invented, answer))


@pytest.mark.parametrize(
    ("question", "levels"),
    [
        ("Which open scholarships can I apply for with a bachelor's degree?", ["master"]),
        ("I have a master's, what can I apply for?", ["doctoral"]),
        ("After my bachelor's, are there PhD scholarships?", ["doctoral"]),
        ("Which bachelor's scholarships are open?", ["bachelor"]),
        ("Does Hungary have a master's scholarship?", ["master"]),
        ("معي بكالوريوس، ما المنح المفتوحة؟", ["master"]),
        ("Lisans mezunuyum, hangi burslara başvurabilirim?", ["master"]),
        ("Yüksek lisans bursları", ["master"]),
    ],
)
def test_a_degree_the_student_has_is_not_the_degree_they_want(question, levels):
    from app.assistant.understand import detect_levels, fold

    assert detect_levels(fold(question)) == levels


# ---------------------------------------------------------------- upgrade of December 2026
def table(symbols):
    return {"data": {"rates": {k: 2.0 for k in symbols}, "date": "2026-12-28"}, "stale": False}


@pytest.fixture
def rates(monkeypatch):
    monkeypatch.setattr(
        "app.assistant.money.external.fx_rates", lambda db, base, symbols: table(symbols)
    )


@pytest.fixture
def swiss(database):
    add("ex-lausanne", "Lausanne Excellence Fellowship", ["master"], date(2027, 1, 10),
        countries=["CH"], funding_type="partial", funding_summary="CHF 10,000 per semester.")  # fmt: skip
    add("ex-zurich", "Zurich Talent Fellowship", ["master"], date(2027, 1, 20),
        countries=["CH"], funding_summary="CHF 13,500 per semester and free housing.")  # fmt: skip
    add("ex-basel", "Basel Merit Fellowship", ["doctoral"], None,
        countries=["CH"], funding_type="unknown", evidence=[])  # fmt: skip


def test_comparison_ranks_only_like_with_like(swiss, monkeypatch):
    out = ask("Lausanne or Zurich: which one closes earlier and which pays more?")["text"]
    assert "**Lausanne Excellence Fellowship** closes first" in out
    assert "**Zurich Talent Fellowship** pays more" in out
    add("ex-geneva", "Geneva Fellowship", ["master"], None, funding_summary="CHF 30,000 a year.")
    out = ask("Does Geneva or Zurich pay more?")["text"]
    assert "do not rank" in out and "pays more in" not in out


def test_amounts_are_converted_with_a_cited_rate(swiss, rates):
    out = ask("How much is the Zurich fellowship in US dollars?")
    assert "13,500 CHF ≈ **13,500 USD**" in out["text"] and "2026-12-28" in out["text"]
    assert any(s["key"].startswith("rate:") for s in out["sources"])


def test_no_rate_is_invented(swiss, rates, monkeypatch):
    assert "no reference rate for EGP" in ask("Zurich fellowship in Egyptian pounds?")["text"]

    def down(*a):
        raise ExternalApiError("down")

    monkeypatch.setattr("app.assistant.money.external.fx_rates", down)
    monkeypatch.setattr("app.assistant.money._failed_until", 0)
    out = ask("How much is the Zurich fellowship in euros?")["text"]
    assert "rate is not available" in out and "≈" not in out


def test_a_wrong_amount_in_the_question_is_corrected(swiss):
    wrong = ask("Is the Zurich fellowship 20000 CHF per semester?")["text"]
    assert "does **not** confirm" in wrong and "13,500" in wrong
    right = ask("Is the Zurich fellowship 13500 CHF per semester?")["text"]
    assert right.startswith("Yes, the official source says the same")


def test_missing_information_is_named(swiss):
    out = ask("What does the Basel fellowship cover?")["text"]
    assert "does not state what it covers" in out


def test_a_level_that_is_not_offered_is_said(swiss):
    out = ask("How much does the Zurich fellowship pay PhD students?")["text"]
    assert "master's study only, not PhD" in out


def test_an_unpublished_year_is_said_to_be_unpublished(swiss):
    out = ask("What is the Zurich fellowship deadline for 2029/30?")["text"]
    assert "2029 has not been published" in out


def test_own_grade_is_compared_only_on_the_same_scale(gks):
    assert "below" in ask("I have a GPA of 2.4 out of 4, can I get GKS?")["text"]
    assert "meets" in ask("My GPA is 3.1/4.0. Is it enough for GKS?")["text"]
    other = ask("My GPA is 4.1 out of 5, enough for GKS?")["text"]
    assert "do not convert grades" in other and "not met" not in other
    assert "scale of your 3.1" in ask("My GPA is 3.1, is that enough for GKS?")["text"]


@pytest.mark.parametrize(
    "question,name",
    [("Is there any scholarship from Harvard?", "Harvard"),
     ("What is the minimum IELTS for Clarendon?", "Clarendon")],
)  # fmt: skip
def test_institutions_without_a_record_are_unknown(swiss, question, name):
    out = ask(question)
    assert out["kind"] == "none" and f"“{name}”" in out["text"]


def test_spelling_mistakes_are_understood(records):
    assert "1 February 2027" in ask("stipendum hungaricum master deadlin")["text"]


def test_answers_with_personal_values_are_not_cached(gks):
    from app.assistant import engine

    engine._answers.clear()
    ask("My GPA is 3.1/4.0. Is it enough for GKS?")
    ask("GKS GPA requirement", profile={"gpa": 3.0, "gpa_scale": 4})
    assert not engine._answers
    first = ask("What GPA does GKS need?")
    first["sources"].clear()  # a caller may change its copy
    assert ask("What GPA does GKS need?")["sources"] and len(engine._answers) == 1


def test_repeated_sentences_are_removed():
    text = "X closes on 1 February 2027 [1]. " * 4 + "It pays 43,700 HUF per month [2]."
    assert writer.drop_repeats(text).count("closes on") == 1
    near = "Master study closes on 1 February 2027. Master study closes on 15 February 2027."
    assert writer.drop_repeats(near) == near


def test_a_rewrite_may_not_move_a_number_or_grant_eligibility():
    moved = "X closes on 1 February 2027 [2] and pays 43,700 HUF [2]."
    assert any("wrong source" in p for p in writer.problems(moved, ANSWER))
    claim = "You are eligible. X closes 1 February 2027 [1] and pays 43,700 HUF [2]."
    assert any("eligibility" in p for p in writer.problems(claim, ANSWER))


def test_call_text_is_split_with_answers_and_without_korean():
    from app.assistant.search import _split

    text = (
        "Q. May I change my final university choice during my degree program? A. No. Changing to "
        "another university is NOT PERMITTED under any circumstances. 문. 대학을 변경할 수 있습니까? 답. 불가합니다."
    )
    pieces = _split(1, text)
    assert "NOT PERMITTED" in pieces[0].text and not any("대학" in p.text for p in pieces)


def test_options_offer_both_models_and_no_external_service(signed_in, monkeypatch):
    monkeypatch.setattr("app.assistant.warm.start", lambda: None)
    out = signed_in.get("/api/assistant/options").json()
    assert set(out) == {"device_models", "stored"}
    refused = signed_in.post("/api/assistant/chat", json={"question": "hi", "writer": "hosted"})
    assert refused.status_code == 422


def test_followups_continue_the_same_scholarship(records):
    first = ask("Stipendium Hungaricum master's deadline")
    assert first["followups"] and "When is the deadline?" not in first["followups"]
    after = ask(first["followups"][0], context=first["context"])
    assert after["kind"] == "facts" and "Stipendium" in after["text"]
    assert not ask("What is the capital of France?")["followups"]


def test_try_again_replaces_the_message(signed_in, records):
    def chat(**extra):
        body = {"question": "Stipendium Hungaricum master's deadline", **extra}
        text = signed_in.post("/api/assistant/chat", json=body).text
        return json.loads(text.split("event: done\ndata: ")[1].split("\n")[0])

    first = chat()
    again = chat(conversation_id=first["conversation_id"], replaces=first["message_id"])
    saved = signed_in.get(f"/api/assistant/conversations/{first['conversation_id']}").json()
    assert [m["id"] for m in saved["messages"]] == [again["message_id"]]


def test_eligibility_without_the_profile_lists_the_rules(gks):
    add("kth", "KTH Scholarship", ["master"], date(2027, 1, 15),
        eligibility=[{"text": "You must be a fee-paying student.", "url": "https://kth.se"}])  # fmt: skip
    for question in ("Am I eligible for GKS?", "Do I qualify for GKS?", "GKS'ye uygun muyum?"):
        answer = ask(question)
        assert answer["kind"] == "facts" and "2.64" in answer["text"]
        assert t("ask_profile", answer["lang"]) in answer["text"]
    unchecked = ask("Am I eligible for the KTH scholarship?")["text"]
    assert "fee-paying" in unchecked and "cannot check KTH Scholarship" in unchecked


def test_names_are_matched_by_their_own_words(records):
    add("sissa-geometry", "SISSA PhD Fellowships in Geometry", ["doctoral"], date(2027, 1, 25))
    add("sissa-analysis", "SISSA PhD Fellowships in Mathematical Analysis", ["doctoral"], date(2027, 1, 26))  # fmt: skip
    add("emjm-multiphase", "Multiphase Systems for Sustainable Engineering", ["master"], source_key="erasmus_mundus", countries=["DE", "FR"])  # fmt: skip
    add("emjm-lexicography", "Master Erasmus Mundus in Lexicography", ["master"], source_key="erasmus_mundus")  # fmt: skip
    text = ask("When does the SISSA geometry PhD close?")["text"]
    assert "25 January 2027" in text and "26 January" not in text
    text = ask("Which countries take part in the Erasmus Mundus master Multiphase Systems for Sustainable Engineering?")["text"]  # fmt: skip
    assert "Germany" in text and "Lexicography" not in text
    # An ordinary phrase from a name is not a name.
    assert "SISSA" not in ask("Which PhD fellowships are open?")["text"].split("\n")[0]


def test_personal_question_shows_the_rules_of_a_record(records):
    add("ubc", "UBC International Scholars Program", ["bachelor"], None, declared_status="Closed",
        eligibility=[{"text": "You must have finished high school after June 2026.", "url": "https://ubc.ca"}])  # fmt: skip
    text = ask("I finished high school in 2024. Can I get the UBC International Scholars award?")["text"]  # fmt: skip
    assert "closed" in text and "after June 2026" in text


def test_citizens_of_the_host_country_are_not_told_yes(gks, monkeypatch):
    rule = {"key": "catalog:gks", "title": "GKS", "quote": "You must not hold Korean citizenship.",
            "url": None, "page": 12, "cycle": "2026", "level": None, "checked": None, "score": 1.0}  # fmt: skip
    monkeypatch.setattr("app.assistant.engine.sentence_with", lambda *a: rule)
    text = ask("Can a South Korean citizen apply for GKS?")["text"]
    assert "do **not meet**" in text and "Korean citizenship" in text


@pytest.mark.parametrize(
    "evidence, draft, reason",
    [
        ("Your 3.4/5 **meets** the published minimum of **3.23/5.0** [1]. It is only one of the rules.",
         "Your 3.4/5 is below the published minimum of 3.23/5.0 [1].", "not met"),
        ("I could not confirm whether **Greece** is on the list. “For Greek citizens or graduates of a Greek university.” [1]",
         "The scholarship is only for Greek citizens [1].", "not confirmed"),
        ("**X** is partly funded [1].\n- €500 a month. [1]", "X is open and pays €500 a month [1].", "open"),
        ("**X** is partly funded [1].\n- €500 a month. [1]",
         "X pays €500 a month [1]. Winning candidates usually show excellent leadership, volunteering and motivation.", "support"),
        ("**X** is fully funded [1].\n- Academic fees and a tax-free maintenance stipend. [1]",
         "X fully covers living costs [1].", "leaves out a fact"),
        ("**X** is for study in **Germany** [1].\nScholarships are awarded through the programme itself.",
         "Scholarships are not awarded through the programme itself. X is for study in Germany [1].", "denial"),
    ],
)  # fmt: skip
def test_drafts_that_change_the_meaning_are_rejected(evidence, draft, reason):
    answer = {"text": evidence, "lang": "en", "sources": [{"n": 1, "quote": evidence}]}
    assert any(reason in p for p in writer.problems(draft, answer))


@pytest.mark.parametrize(
    "draft, ok",
    [
        ("The Rhodes Scholarship is currently accepting applications [1].", False),
        ("The Rhodes Scholarship accepts applications this cycle [1].", False),
        ("The Rhodes Scholarship is offered this cycle [1].", False),
        ("The Rhodes Scholarship is no longer accepting applications [1].", True),
        ("The Rhodes Scholarship is closed for this cycle [1].", True),
    ],
)
def test_a_draft_must_keep_the_status(draft, ok):
    text = "**Rhodes Scholarship** is closed for this cycle [1]. No exact closing date is recorded."
    answer = {"text": text, "lang": "en", "sources": [{"n": 1, "quote": "Applications closed."}]}
    assert (writer.problems(writer.finish(draft, answer), answer) == []) is ok


def test_an_added_yes_is_removed():
    answer = {"text": "Citizens of **Canada** meet the published nationality rule of **Lund** [1].",
              "lang": "en", "sources": [{"n": 1, "quote": "Outside the EU/EEA."}]}  # fmt: skip
    text = writer.finish("Yes, Canada meets the nationality rule of Lund [1].", answer)
    assert text.startswith("Canada meets") and writer.problems(text, answer) == []
    echoed = "And Lund? Citizens of Canada meet the nationality rule of Lund [1]."
    assert writer.finish(echoed, answer).startswith("Citizens")


def test_rewording_is_offered_only_for_plain_facts(records):
    offered = lambda q: writer.may_reword(q, ask(q))  # noqa: E731
    assert offered("When is the Stipendium Hungaricum master's deadline?")
    assert not offered("Can I apply for the Stipendium Hungaricum master's?")
    assert not offered("Who may apply for the Stipendium Hungaricum master's?")
    assert not offered("Stipendium Hungaricum yüksek lisans son başvuru tarihi ne zaman?")
    assert not offered("Compare the Stipendium Hungaricum and GKS deadlines")


def test_two_passports(records):
    add("radboud", "Radboud Scholarship Programme", ["master"], None,
        eligibility=[{"text": "hold a non-EU/non-EEA passport.", "url": "https://ru.nl"}])  # fmt: skip
    text = ask("I have Turkish and French citizenship. Can I get the Radboud scholarship?")["text"]
    assert "do **not meet**" in text and "France" in text
    text = ask("I hold Egyptian and Moroccan passports. Can I get the Radboud scholarship?")["text"]
    assert "two citizenships" in text and "non-EU/non-EEA" in text


def test_a_country_in_a_scholarship_name_is_not_a_nationality(records):
    add("eiffel", "France Excellence Eiffel Scholarship", ["master", "doctoral"], date(2027, 1, 6))
    text = ask("What is the deadline of the France Excellence Eiffel Scholarship?")["text"]
    assert "6 January 2027" in text and "country list" not in text


@pytest.mark.parametrize(
    "question, topics",
    [
        ("Is Chevening open for applications right now?", ["deadline"]),
        ("How much work experience does Chevening ask for?", ["experience"]),
        ("Does Chevening pay for my wife?", ["family"]),
        ("How many universities can I pick when I apply for GKS?", []),
        ("What does GKS pay and is housing included?", ["stipend", "housing", "funding"]),
        ("What do I need to apply for GKS, and when does it close?", ["deadline", "eligibility"]),
    ],
)
def test_topics(question, topics):
    assert understand(question, []).topics == topics


def test_korean_names_a_citizenship_only_when_it_is_one():
    for question in (
        "I hold dual Korean-Canadian nationality. May I apply for GKS?",
        "I am half Korean and have a Korean passport. Can I apply for GKS?",
    ):
        assert "KR" in understand(question, []).citizens
    assert "KR" not in understand("I am Brazilian. Can I get the Korean government scholarship?", []).citizens  # fmt: skip


def test_possessive_names(records):
    add("warwick", "Warwick Postgraduate Research Scholarships", ["doctoral"], date(2026, 12, 10))
    assert (
        "10 December 2026" in ask("Warwick's research scholarship closes in March, right?")["text"]
    )


def test_admission_chances_are_refused_in_every_language():
    for question in ("كم نسبة قبولي في المنحة؟", "Bursu kazanma ihtimalim yüzde kaç?"):
        assert understand(question, []).chances


def test_opening_the_page_renews_expired_exchange_rates(monkeypatch):
    from app.assistant import warm

    asked = []
    monkeypatch.setattr(warm, "_done", True)
    monkeypatch.setattr(warm.money, "rate", lambda db, a, b: asked.append((a, b)))
    monkeypatch.setattr(warm.search, "index_of", lambda *a: pytest.fail("loaded twice"))
    warm.start()
    assert asked == [("EUR", "USD")]
