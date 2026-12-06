"""Answer generation.

With GROQ_API_KEY set, calls Groq's OpenAI-compatible chat endpoint.
Without a key, falls back to an extractive answer (the best-matching passage)
so the whole pipeline stays runnable and testable offline.
"""
from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator

import httpx

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

NO_ANSWER = (
    "I couldn't find that in the documentation, so I don't want to guess. "
    "A human support agent can help with this."
)

SYSTEM_PROMPT = """You are a customer-support assistant. Answer ONLY using the numbered sources below.
- Cite the sources you used inline as [1], [2], matching their numbers.
- If the sources do not contain the answer, say you could not find it. Do not guess.
- Be concise and friendly."""


def _build_user_prompt(question: str, sources: list[dict]) -> str:
    numbered = "\n\n".join(
        f"[{i}] ({s['title']})\n{s['text']}" for i, s in enumerate(sources, start=1)
    )
    return f"Sources:\n{numbered}\n\nCustomer question: {question}"


STREAM_DELAY = float(os.getenv("STREAM_DELAY", "0.02"))  # pacing for non-LLM replies


def _paced_words(text: str) -> Iterator[str]:
    """Emit a canned/extractive answer word by word so the UI streams uniformly."""
    for word in text.split(" "):
        yield word + " "
        if STREAM_DELAY:
            time.sleep(STREAM_DELAY)


def _groq_stream(question: str, sources: list[dict], api_key: str) -> Iterator[str]:
    body = {
        "model": MODEL,
        "temperature": 0,
        "stream": True,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(question, sources)},
        ],
    }
    with httpx.stream(
        "POST", GROQ_URL, headers={"Authorization": f"Bearer {api_key}"}, json=body, timeout=30
    ) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line.startswith("data: "):
                continue
            payload = line[6:].strip()
            if payload == "[DONE]":
                break
            delta = json.loads(payload)["choices"][0]["delta"].get("content")
            if delta:
                yield delta


def stream_answer(question: str, sources: list[dict]) -> tuple[str, Iterator[str]]:
    """Return (mode, iterator of text pieces). Same modes as answer_question()."""
    if not sources:
        return "no_answer", _paced_words(NO_ANSWER)
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return "extractive", _paced_words(f"{sources[0]['text']} [1]")
    return "llm", _groq_stream(question, sources, api_key)


def answer_question(question: str, sources: list[dict]) -> dict:
    """Return {"answer": str, "mode": "llm" | "extractive" | "no_answer"}."""
    if not sources:
        return {"answer": NO_ANSWER, "mode": "no_answer"}

    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        best = sources[0]
        return {"answer": f"{best['text']} [1]", "mode": "extractive"}

    resp = httpx.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": MODEL,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_prompt(question, sources)},
            ],
        },
        timeout=30,
    )
    resp.raise_for_status()
    return {"answer": resp.json()["choices"][0]["message"]["content"], "mode": "llm"}
