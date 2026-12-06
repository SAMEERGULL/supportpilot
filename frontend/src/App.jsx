import { useEffect, useRef, useState } from "react";
import { fetchDocuments, streamChat, uploadDocument } from "./api.js";
import "./styles.css";

const SUGGESTIONS = [
  "How much does the Pro plan cost?",
  "Can I get a refund on an annual plan?",
  "How do I set up SSO?",
  "What's the weather like today?",
];

const MODE_LABEL = {
  llm: "AI answer from your docs",
  extractive: "Best matching passage (no API key set)",
  no_answer: "Not found in docs",
};

export default function App() {
  const [messages, setMessages] = useState([]); // {id, role, text, sources, mode, streaming, error}
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [docs, setDocs] = useState([]);
  const [docsError, setDocsError] = useState("");
  const [uploadMsg, setUploadMsg] = useState("");
  const [highlight, setHighlight] = useState(null); // {msgId, n}
  const endRef = useRef(null);
  const abortRef = useRef(null);
  const nextId = useRef(1);

  const loadDocs = () =>
    fetchDocuments()
      .then((d) => {
        setDocs(d);
        setDocsError("");
      })
      .catch(() => setDocsError("Backend not reachable"));

  useEffect(() => {
    loadDocs();
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  const patch = (id, fn) =>
    setMessages((ms) => ms.map((m) => (m.id === id ? { ...m, ...fn(m) } : m)));

  async function ask(question) {
    const q = question.trim();
    if (!q || busy) return;
    const userId = nextId.current++;
    const botId = nextId.current++;
    setMessages((ms) => [
      ...ms,
      { id: userId, role: "user", text: q },
      { id: botId, role: "assistant", text: "", sources: [], mode: null, streaming: true },
    ]);
    setInput("");
    setBusy(true);
    setHighlight(null);
    abortRef.current = new AbortController();

    await streamChat(q, {
      signal: abortRef.current.signal,
      onSources: ({ sources, mode }) => patch(botId, () => ({ sources, mode })),
      onToken: (t) => patch(botId, (m) => ({ text: m.text + t })),
      onDone: () => patch(botId, () => ({ streaming: false })),
      onError: (msg) => patch(botId, () => ({ streaming: false, error: msg })),
    });
    patch(botId, () => ({ streaming: false }));
    setBusy(false);
  }

  function stop() {
    abortRef.current?.abort();
  }

  async function onUpload(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      const r = await uploadDocument(file);
      setUploadMsg(`Added ${r.name} (${r.chunks} chunks)`);
      loadDocs();
    } catch (err) {
      setUploadMsg(err.message);
    }
  }

  function onCite(msgId, n) {
    setHighlight({ msgId, n });
    document.getElementById(`src-${msgId}-${n}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <h1>SupportPilot</h1>
        <p className="tag">AI support agent, answers only from your docs.</p>

        <h2>Knowledge base</h2>
        {docsError && <p className="warn">{docsError}</p>}
        <ul className="docs">
          {docs.map((d) => (
            <li key={d.name} title={d.name}>
              <span>{d.title}</span>
              <small>{d.chunks} chunks</small>
            </li>
          ))}
        </ul>
        <label className="upload">
          + Upload .md / .txt
          <input type="file" accept=".md,.txt" onChange={onUpload} hidden />
        </label>
        {uploadMsg && <p className="note">{uploadMsg}</p>}
      </aside>

      <main className="chat">
        <div className="messages" aria-live="polite">
          {messages.length === 0 && (
            <div className="empty">
              <h2>Ask a support question</h2>
              <p>Answers cite the docs they came from. Try one:</p>
              <div className="chips">
                {SUGGESTIONS.map((s) => (
                  <button key={s} onClick={() => ask(s)} disabled={busy}>
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m) => (
            <Message key={m.id} m={m} highlight={highlight} onCite={onCite} />
          ))}
          <div ref={endRef} />
        </div>

        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about plans, refunds, security…"
            aria-label="Your question"
            maxLength={2000}
          />
          {busy ? (
            <button type="button" className="stop" onClick={stop}>
              Stop
            </button>
          ) : (
            <button type="submit" disabled={!input.trim()}>
              Send
            </button>
          )}
        </form>
      </main>
    </div>
  );
}

function Message({ m, highlight, onCite }) {
  if (m.role === "user") return <div className="bubble user">{m.text}</div>;

  return (
    <div className="bubble assistant">
      {m.mode && <div className={`mode mode-${m.mode}`}>{MODE_LABEL[m.mode]}</div>}
      <div className="text">
        {renderWithCitations(m.text, m.sources, (n) => onCite(m.id, n))}
        {m.streaming && <span className="cursor" aria-hidden="true" />}
        {!m.text && m.streaming && !m.error && <span className="thinking">Searching docs…</span>}
      </div>
      {m.error && <div className="error">{m.error}</div>}
      {m.sources?.length > 0 && (
        <div className="sources">
          <div className="sources-title">Sources</div>
          {m.sources.map((s) => (
            <div
              key={s.id}
              id={`src-${m.id}-${s.id}`}
              className={`source ${highlight?.msgId === m.id && highlight.n === s.id ? "hl" : ""}`}
            >
              <div className="source-head">
                <span className="num">{s.id}</span>
                <strong>{s.title}</strong>
                <small>
                  {s.doc_name} · match {Math.round(s.score * 100)}%
                </small>
              </div>
              <p>{s.snippet}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** Turn "[1]" markers into clickable badges (only when that source exists). */
function renderWithCitations(text, sources = [], onCite) {
  return text.split(/(\[\d+\])/g).map((part, i) => {
    const hit = part.match(/^\[(\d+)\]$/);
    if (hit && sources.some((s) => s.id === Number(hit[1]))) {
      const n = Number(hit[1]);
      return (
        <button key={i} className="cite" onClick={() => onCite(n)} aria-label={`Show source ${n}`}>
          {n}
        </button>
      );
    }
    return part;
  });
}
