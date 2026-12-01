/* Talks to the notes model running on THIS computer (notes-model/server.py). Nothing goes to the internet. */

export const DEFAULT_URL = "http://localhost:8765";
const KEY = "daybook-notes-url";

export const getUrl = () => {
  try { return localStorage.getItem(KEY) || DEFAULT_URL; } catch { return DEFAULT_URL; }
};
export const setUrl = (u) => {
  try {
    const clean = String(u || "").trim().replace(/\/+$/, "");
    if (clean && clean !== DEFAULT_URL) localStorage.setItem(KEY, clean); else localStorage.removeItem(KEY);
  } catch { /* storage unavailable */ }
};

async function call(path, body, timeoutMs) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(getUrl() + path, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: ctl.signal,
    });
    if (!r.ok) {
      let detail = "";
      try { const j = await r.json(); detail = typeof j.detail === "string" ? j.detail : ""; } catch { /* not json */ }
      throw new Error(detail || `The notes model answered with an error (${r.status}).`);
    }
    return await r.json();
  } finally {
    clearTimeout(timer);
  }
}

export const health = () => call("/health", undefined, 2500);
export const makePointers = (notes) => call("/pointers", { notes }, 180000);
export const savePair = (notes, pointers) => call("/pairs", { notes, pointers }, 10000);
export const reloadModel = () => call("/reload", {}, 180000);
