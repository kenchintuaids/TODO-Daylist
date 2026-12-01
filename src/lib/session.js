/* "Stay signed in": remembers who you are (never the Google access token) until you press Sign out. */

const SESSION_KEY = "daybook-session";

export function loadSession() {
  try {
    const s = JSON.parse(localStorage.getItem(SESSION_KEY) || "null");
    if (!s || typeof s.email !== "string" || !s.email) return null;
    if (s.preview && !import.meta.env.DEV) return null; // the local preview login never works on a deployed site
    return { email: s.email, name: s.name || s.email, picture: s.picture || "", preview: Boolean(s.preview) };
  } catch {
    return null;
  }
}

export function saveSession(s) {
  try {
    localStorage.setItem(SESSION_KEY, JSON.stringify({ email: s.email, name: s.name, picture: s.picture || "", preview: Boolean(s.preview) }));
  } catch { /* storage unavailable */ }
}

export function clearSession() {
  try { localStorage.removeItem(SESSION_KEY); } catch { /* storage unavailable */ }
}
