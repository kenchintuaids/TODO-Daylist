/* Basic in-browser summarizer. Used only when the notes model on your computer isn't running.
   It picks the most important lines (decisions, actions, deadlines, risks). It does not learn. */

const STOP = new Set("a an the and or but if of to in on for with at by from as is are was were be been it this that these those we you i they he she our your their its so then also just can could will would should shall may might do does did have has had not no yes there here which who whom what when where how about into over under than too very".split(" "));
const ABBR = new Set(["dr", "mr", "mrs", "ms", "prof", "vs", "etc", "e.g", "i.e", "fig", "no", "approx", "inc", "ltd", "st"]);
const CUES = [
  [/\b(decid\w*|agree\w*|approv\w*|finali[sz]\w*|conclud\w*|confirm\w*)\b/i, 3],
  [/\b(action|todo|to-do|to do|next steps?|follow[- ]?ups?|assign\w*|owner|responsible)\b/i, 3],
  [/\b(will|shall|must|needs? to|has to|have to|should|going to|plans? to)\b/i, 2],
  [/\b(deadline|due|asap|before|by (?:eod|tomorrow|today|monday|tuesday|wednesday|thursday|friday|next week|this week))\b/i, 2.5],
  [/\b(block\w*|issue|risk|delay\w*|problem|bug|fail\w*|concern)\b/i, 2],
  [/\b(complet\w*|finish\w*|done|releas\w*|deploy\w*|ship\w*|launch\w*|merged|resolved|fixed|implemented)\b/i, 1.5],
  [/\b(started|working on|in progress|update|status|demo|review\w*|presented|proposed|suggest\w*)\b/i, 1],
];
const FILLER = /^(?:so|also|then|and|but|ok(?:ay)?|well|basically|actually|just|next|firstly|first|finally|overall|in summary|we (?:also )?(?:discussed|talked about|spoke about|went through)(?: that| about)?|(?:the )?team (?:discussed|talked about)(?: that)?)[\s,:-]+/i;
const BULLET = /^\s*(?:[-*\u2022]+|\(?\d{1,2}[.)])\s+/;

function splitSentences(line) {
  const out = [];
  let start = 0;
  const re = /[.!?]+\s+/g;
  let m;
  while ((m = re.exec(line))) {
    const before = line.slice(start, m.index).split(/\s+/).filter(Boolean);
    const last = (before[before.length - 1] || "").toLowerCase().replace(/\.+$/, "");
    const next = line.charAt(m.index + m[0].length);
    if (ABBR.has(last) || !next || !/[A-Z0-9"'(]/.test(next)) continue;
    out.push(line.slice(start, m.index + m[0].trimEnd().length).trim());
    start = m.index + m[0].length;
  }
  out.push(line.slice(start).trim());
  return out.filter(Boolean);
}

const words = (s) => (s.toLowerCase().match(/[a-z0-9']+/g) || []).filter((w) => !STOP.has(w) && w.length > 2);

function tidy(s, maxWords = 22) {
  let t = s.replace(BULLET, "").trim();
  for (let i = 0; i < 3; i += 1) {
    const n = t.replace(FILLER, "");
    if (n === t) break;
    t = n;
  }
  t = t.replace(/\s+/g, " ").replace(/^[\s\-:;,.]+|[\s\-:;,.]+$/g, "");
  const ws = t.split(" ");
  if (ws.length > maxWords) {
    let head = ws.slice(0, maxWords).join(" ");
    const cut = Math.max(head.lastIndexOf(", "), head.lastIndexOf("; "), head.lastIndexOf(" - "));
    if (cut > head.length * 0.5) head = head.slice(0, cut);
    t = head.replace(/[\s,;-]+$/, "");
  }
  return t ? t[0].toUpperCase() + t.slice(1) : "";
}

export function basicPointers(text, maxPoints = 10) {
  const cands = String(text || "").split(/\r?\n+/).map((l) => l.replace(BULLET, "").trim()).filter(Boolean)
    .flatMap(splitSentences).filter((c) => c.split(/\s+/).length >= 3);
  if (!cands.length) return [];
  if (cands.length <= 3) return cands.map((c) => tidy(c)).filter(Boolean);
  const freq = new Map();
  cands.forEach((c) => new Set(words(c)).forEach((w) => freq.set(w, (freq.get(w) || 0) + 1)));
  const top = Math.max(...freq.values()) || 1;
  const scored = cands.map((c, i) => {
    const ws = words(c);
    const centrality = ws.length ? ws.reduce((a, w) => a + freq.get(w), 0) / ws.length / top : 0;
    const cue = CUES.reduce((a, [rx, w]) => a + (rx.test(c) ? w : 0), 0);
    let score = Math.min(cue, 6) + 1.5 * centrality;
    if (/\d/.test(c)) score += 0.8;
    if (i === 0) score += 0.6; else if (i === 1) score += 0.3;
    const n = c.split(/\s+/).length;
    if (n > 40) score -= 1;
    if (n < 4) score -= 2;
    return { score, i };
  });
  const k = Math.max(3, Math.min(maxPoints, Math.round(cands.length * 0.55)));
  const keep = scored.sort((a, b) => b.score - a.score).slice(0, k).map((s) => s.i).sort((a, b) => a - b);
  const seen = new Set();
  return keep.map((i) => tidy(cands[i])).filter((p) => p && !seen.has(p.toLowerCase()) && seen.add(p.toLowerCase()));
}
