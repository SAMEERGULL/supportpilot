"""Answer generation.

With GROQ_API_KEY set, calls Groq's OpenAI-compatible chat endpoint.
Without a key, falls back to an extractive answer (the best-matching passage)
so the whole pipeline stays runnable and testable offline.
"""
from __future__ import annotations

import os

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
