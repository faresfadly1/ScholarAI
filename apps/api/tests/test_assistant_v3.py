"""The student-facing assistant: understanding, evidence rules, rewriting checks and conversations."""

import json
from datetime import date

import pytest

from app.api import assistant as api
from app.assistant import writer
from app.assistant.engine import compose
from app.assistant.understand import detect_language, understand
from app.db.session import SessionLocal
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


def hosted(monkeypatch, pieces):
    calls = []
    for key, value in {"hosted_llm_api_key": "k", "hosted_llm_base_url": "https://llm.example/v1",
                       "hosted_llm_model": "m"}.items():  # fmt: skip
        monkeypatch.setattr(writer.settings, key, value)

    def stream(prompt):
        calls.append(prompt)
        yield from pieces

    monkeypatch.setattr(writer, "stream_hosted", stream)
    return calls


QUESTION = "When is the Stipendium Hungaricum master's deadline?"


def test_hosted_is_off_without_a_key_and_without_consent(signed_in, records, gks, monkeypatch):
    assert signed_in.get("/api/assistant/options").json()["hosted"] is False
    assert chat(signed_in, QUESTION, writer="hosted")[-2][1]["mode"] == "evidence"
    calls = hosted(monkeypatch, ["unused"])
    chat(signed_in, QUESTION)
    mine = "Am I eligible for the GKS master's?"
    chat(signed_in, mine, writer="hosted", use_profile=True)  # no consent to share the profile
    assert calls == []
    chat(signed_in, mine, writer="hosted", use_profile=True, share_profile=True)
    assert len(calls) == 1


def test_hosted_rewrite_is_streamed_and_checked(signed_in, records, monkeypatch):
    hosted(monkeypatch, ["Applications close on ", "1 February 2027 [1]."])
    out = chat(signed_in, QUESTION, writer="hosted")
    assert [n for n, _ in out] == ["status", "answer", "status", "delta", "delta", "answer", "done"]
    assert out[-2][1]["mode"] == "hosted" and out[-2][1]["evidence_text"]


def test_invented_date_is_rejected(signed_in, records, monkeypatch):
    hosted(monkeypatch, ["Applications close on 9 March 2027 [1]."])
    out = chat(signed_in, QUESTION, writer="hosted")
    assert ("rewrite_skipped", {"reason": "failed_check"}) in out
    cid = out[-1][1]["conversation_id"]
    stored = signed_in.get(f"/api/assistant/conversations/{cid}").json()["messages"][0]["answer"]
    assert stored["mode"] == "evidence" and "9 March" not in stored["text"]


def test_daily_limit_and_provider_failure_keep_the_evidence(signed_in, records, monkeypatch):
    hosted(monkeypatch, ["x"])
    monkeypatch.setattr(writer.settings, "hosted_llm_daily_limit", 0)
    assert ("rewrite_skipped", {"reason": "daily_limit"}) in chat(
        signed_in, QUESTION, writer="hosted"
    )
    monkeypatch.setattr(writer, "take_hosted_turn", lambda: True)

    def broken(prompt):
        raise RuntimeError("down")
        yield

    monkeypatch.setattr(writer, "stream_hosted", broken)
    assert ("rewrite_skipped", {"reason": "unavailable"}) in chat(
        signed_in, QUESTION, writer="hosted"
    )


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
    from app.genai.profiles import eligibility_profile, with_document_facts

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
