import { useEffect, useState } from "react";

const API = "http://localhost:8000";

export default function App() {
  const [status, setStatus] = useState("checking...");

  useEffect(() => {
    fetch(`${API}/health`)
      .then((r) => r.json())
      .then((d) => setStatus(`backend ${d.status} (phase ${d.phase})`))
      .catch(() => setStatus("backend not reachable -- is uvicorn running?"));
  }, []);

  return (
    <main style={{ fontFamily: "system-ui", maxWidth: 640, margin: "4rem auto" }}>
      <h1>SupportPilot</h1>
      <p>AI support agent with human-approved actions.</p>
      <p>
        <strong>Status:</strong> {status}
      </p>
    </main>
  );
}
