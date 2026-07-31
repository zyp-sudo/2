/** Debug-mode NDJSON helper — session acfb03 */
const ENDPOINT = "http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146";
const SESSION = "acfb03";
const BUFFER_KEY = "debug-acfb03-buffer";

export function agentLog(payload: {
  hypothesisId: string;
  location: string;
  message: string;
  data?: Record<string, unknown>;
  runId?: string;
}) {
  const entry = {
    sessionId: SESSION,
    runId: payload.runId || "recheck",
    hypothesisId: payload.hypothesisId,
    location: payload.location,
    message: payload.message,
    data: payload.data || {},
    timestamp: Date.now(),
  };
  try {
    const raw = sessionStorage.getItem(BUFFER_KEY);
    const list = raw ? JSON.parse(raw) : [];
    list.push(entry);
    sessionStorage.setItem(BUFFER_KEY, JSON.stringify(list.slice(-100)));
  } catch {}
  // #region agent log
  fetch(ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Debug-Session-Id": SESSION },
    body: JSON.stringify(entry),
  }).catch(() => {});
  // Mirror into workspace NDJSON via gateway (ingest may not write the file).
  fetch("/api/debug-session-log", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(entry),
  }).catch(() => {});
  // #endregion
}
