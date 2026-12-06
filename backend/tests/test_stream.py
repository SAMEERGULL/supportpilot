import json
from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from app import llm
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def no_delay(monkeypatch):
    monkeypatch.setattr(llm, "STREAM_DELAY", 0)


def read_events(client, question):
    """POST /chat/stream and parse the SSE body into [(event, data), ...]."""
    with client.stream("POST", "/chat/stream", json={"question": question}) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        body = "".join(r.iter_text())
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_offline_stream_order_and_content(client, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    events = read_events(client, "How much does the Pro plan cost?")
    names = [n for n, _ in events]
    assert names[0] == "sources" and names[-1] == "done"
    assert set(names[1:-1]) == {"token"}
    assert events[0][1]["mode"] == "extractive"
    assert events[0][1]["sources"][0]["doc_name"] == "02_plans_and_pricing.md"
    text = "".join(d["text"] for n, d in events if n == "token")
    assert "$12" in text and "[1]" in text


def test_stream_refuses_without_calling_llm(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    monkeypatch.setattr(llm.httpx, "stream", lambda *a, **k: pytest.fail("LLM called"))
    events = read_events(client, "Who won the 2018 World Cup?")
    assert events[0][1]["mode"] == "no_answer"
    assert events[0][1]["sources"] == []
    text = "".join(d["text"] for n, d in events if n == "token")
    assert "couldn't find" in text


class FakeGroqResponse:
    def __init__(self, lines):
        self._lines = lines

    def raise_for_status(self):
        pass

    def iter_lines(self):
        yield from self._lines


def sse_line(content):
    return "data: " + json.dumps({"choices": [{"delta": {"content": content}}]})


def test_groq_stream_is_parsed_into_tokens(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    captured = {}

    @contextmanager
    def fake_stream(method, url, headers, json, timeout):
        captured["body"] = json
        yield FakeGroqResponse([
            sse_line("Pro is "),
            "",  # blank keep-alive lines must be ignored
            sse_line("$12 [1]."),
            "data: " + __import__("json").dumps({"choices": [{"delta": {}}]}),  # empty delta
            "data: [DONE]",
        ])

    monkeypatch.setattr(llm.httpx, "stream", fake_stream)
    events = read_events(client, "How much does Pro cost?")
    assert events[0][1]["mode"] == "llm"
    assert "".join(d["text"] for n, d in events if n == "token") == "Pro is $12 [1]."
    assert events[-1][0] == "done"
    assert captured["body"]["stream"] is True


def test_provider_failure_is_reported_in_band(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")

    @contextmanager
    def failing_stream(*a, **k):
        raise httpx.ConnectError("boom")
        yield  # pragma: no cover

    monkeypatch.setattr(llm.httpx, "stream", failing_stream)
    events = read_events(client, "How much does Pro cost?")
    assert [n for n, _ in events] == ["sources", "error"]
    assert "ConnectError" in events[-1][1]["message"]
