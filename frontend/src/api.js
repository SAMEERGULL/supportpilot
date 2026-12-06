export const API = import.meta.env.VITE_API_URL || "http://localhost:8000";

/** Parse one SSE block ("event: x\ndata: {...}") into {event, data}. */
export function parseSSEBlock(block) {
  let event = "message";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) event = line.slice(7).trim();
    else if (line.startsWith("data: ")) data += line.slice(6);
  }
  return data ? { event, data: JSON.parse(data) } : null;
}

/**
 * POST a question and call handlers as events arrive.
 * (EventSource can't POST, so we read the response stream by hand.)
 */
export async function streamChat(question, { onSources, onToken, onDone, onError, signal }) {
  let res;
  try {
    res = await fetch(`${API}/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
      signal,
    });
  } catch (err) {
    if (err.name !== "AbortError") onError("Can't reach the backend. Is uvicorn running on port 8000?");
    return;
  }
  if (!res.ok) {
    onError(`Server error (${res.status}).`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buffer.indexOf("\n\n")) !== -1) {
        const parsed = parseSSEBlock(buffer.slice(0, idx));
        buffer = buffer.slice(idx + 2);
        if (!parsed) continue;
        if (parsed.event === "sources") onSources(parsed.data);
        else if (parsed.event === "token") onToken(parsed.data.text);
        else if (parsed.event === "error") onError(parsed.data.message);
        else if (parsed.event === "done") onDone();
      }
    }
  } catch (err) {
    if (err.name !== "AbortError") onError("The connection dropped mid-answer.");
  }
}

export async function fetchDocuments() {
  const res = await fetch(`${API}/documents`);
  if (!res.ok) throw new Error("documents request failed");
  return (await res.json()).documents;
}

export async function uploadDocument(file) {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API}/documents`, { method: "POST", body: form });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(detail.detail || "Upload failed");
  }
  return res.json();
}
