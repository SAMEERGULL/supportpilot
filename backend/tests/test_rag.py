import pytest
from fastapi.testclient import TestClient

from app import llm
from app.main import app
from app.rag import store

# (question, doc that must be the top hit)
RETRIEVAL_CASES = [
    ("How much does the Pro plan cost?", "02_plans_and_pricing.md"),
    ("Can I get a refund on my annual subscription?", "03_refund_policy.md"),
    ("How do I set up SSO with Okta?", "05_security_and_sso.md"),
    ("I lost my 2FA device", "07_account_and_login_issues.md"),
    ("How do I export all my data?", "08_data_export_and_deletion.md"),
    ("Does it work with Slack?", "06_integrations.md"),
    ("How do I downgrade my plan?", "04_changing_or_canceling_plan.md"),
]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:  # runs lifespan -> loads docs
        yield c


@pytest.mark.parametrize("question,expected_doc", RETRIEVAL_CASES)
def test_top_hit_is_correct_doc(client, question, expected_doc):
    hits = store.search(question, k=3)
    assert hits, f"no hits for: {question}"
    assert hits[0]["doc_name"] == expected_doc


def test_irrelevant_question_returns_no_sources(client):
    assert store.search("What is the airspeed velocity of an unladen swallow?") == []


def test_chat_offline_returns_answer_with_sources(client, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    r = client.post("/chat", json={"question": "How much does the Pro plan cost?"})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "extractive"
    assert "$12" in body["answer"]
    assert body["sources"][0]["doc_name"] == "02_plans_and_pricing.md"


def test_chat_refuses_when_not_in_docs(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")  # must NOT be called
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: pytest.fail("LLM called"))
    r = client.post("/chat", json={"question": "Who won the 2018 World Cup?"})
    body = r.json()
    assert body["mode"] == "no_answer"
    assert body["sources"] == []


def test_llm_path_sends_sources_and_returns_answer(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    captured = {}

    class FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "Pro is $12/member/month [1]."}}]}

    def fake_post(url, headers, json, timeout):
        captured["prompt"] = json["messages"][1]["content"]
        return FakeResp()

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    r = client.post("/chat", json={"question": "How much does Pro cost?"})
    body = r.json()
    assert body["mode"] == "llm"
    assert "[1]" in body["answer"]
    assert "$12 per member per month" in captured["prompt"]  # source text reached the model


def test_upload_then_retrieve(client):
    files = {"file": ("shipping.md", b"# Shipping\n\nWe ship hardware kits worldwide within 5 days.", "text/markdown")}
    assert client.post("/documents", files=files).status_code == 200
    hits = store.search("how long does shipping of hardware take")
    assert hits[0]["doc_name"] == "shipping.md"


def test_upload_rejects_bad_type(client):
    files = {"file": ("evil.exe", b"x", "application/octet-stream")}
    assert client.post("/documents", files=files).status_code == 400
