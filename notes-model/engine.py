"""Turns meeting minutes into short bullet-point pointers. Runs entirely on this computer.

Three modes, chosen automatically (best available first):

  finetuned   your own model, trained by train.py and saved in ./model
  zero-shot   the open Flan-T5 base model from the local Hugging Face cache (no training yet)
  extractive  no model at all: picks the most important lines. Works with nothing installed.

Nothing here talks to an online service. The only time anything is downloaded is when you
explicitly run `python engine.py --download` (one time, to fetch the open base model's weights).
"""
import argparse
import os
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL_DIR = Path(os.environ.get("NOTES_MODEL_DIR", HERE / "model"))
BASE_MODEL = os.environ.get("NOTES_BASE_MODEL", "google/flan-t5-base")

# The same prompt is used for training and for answering, so the model sees one consistent task.
PROMPT = "Turn these meeting minutes into short bullet points.\n\nMinutes:\n{notes}\n\nBullet points:"
# T5 has no newline character, so pointers are joined with one of its spare sentinel tokens.
SEP = "<extra_id_0>"

# ---------------------------------------------------------------- text helpers

_BULLET = re.compile(r"^\s*(?:[-*\u2022\u2023\u25e6\u2043\u2219]+|\(?\d{1,2}[.)])\s+")
_ABBR = {"dr", "mr", "mrs", "ms", "prof", "vs", "etc", "e.g", "i.e", "fig", "no", "approx", "inc", "ltd", "st"}
_CHARMAP = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
    "\u2026": "...", "\u2022": "-", "\u00a0": " ", "{": "(", "}": ")", "~": "-",
})


def strip_bullet(s):
    return _BULLET.sub("", s).strip()


def normalize_chars(s):
    return s.translate(_CHARMAP)


def split_sentences(line):
    """Split one line into sentences without cutting at 'Dr.' or 'e.g.'."""
    pieces, start = [], 0
    for m in re.finditer(r"[.!?]+\s+", line):
        before = line[start:m.start()].split()
        last = before[-1].lower().rstrip(".") if before else ""
        nxt = line[m.end():m.end() + 1]
        if last in _ABBR or not nxt or not (nxt.isupper() or nxt.isdigit() or nxt in "\"'("):
            continue
        pieces.append(line[start:m.start() + len(m.group(0).rstrip())].strip())
        start = m.end()
    pieces.append(line[start:].strip())
    return [p for p in pieces if p]


def sentences(text):
    out = []
    for raw in re.split(r"[\r\n]+", normalize_chars(text)):
        line = strip_bullet(raw.strip())
        if line:
            out.extend(split_sentences(line))
    return out


def clean_notes(text):
    """Minutes as clear sentences on one line: bullets/numbering removed, every line ends in punctuation."""
    lines = []
    for raw in re.split(r"[\r\n]+", normalize_chars(text)):
        line = strip_bullet(raw.strip())
        if not line:
            continue
        if not re.search(r"[.!?:;]$", line):
            line += "."
        lines.append(line)
    return " ".join(lines)


def split_pointers(text):
    """Turn whatever the model wrote into a clean list of short pointers."""
    text = re.sub(r"</s>|<pad>|<unk>", " ", text)
    text = re.sub(r"\s*<extra_id_\d+>\s*", "\n", text).strip()
    if "\n" in text:
        parts = text.split("\n")
    else:  # models often answer on one line: "- a - b - c", "1. a 2. b", "a. b."
        parts = re.split(r"\s+[-*\u2022]\s+|\s*\u2022\s*|\s+\d{1,2}[.)]\s+", text)
        if len(parts) <= 1:
            parts = split_sentences(text)
    out, seen = [], set()
    for p in parts:
        p = re.sub(r"\s+", " ", strip_bullet(normalize_chars(p))).strip(" .;,")
        if len(p.split()) < 2 or p.lower() in seen:
            continue
        seen.add(p.lower())
        out.append(p[:1].upper() + p[1:])
    return out


# ---------------------------------------------------------------- extractive baseline (no model)

_STOP = set("""a an the and or but if of to in on for with at by from as is are was were be been it this that these those
we you i they he she our your their its so then also just can could will would should shall may might do does did have has had
not no yes there here which who whom what when where how about into over under than too very""".split())

_CUES = [
    (r"\b(decid(?:ed|e|ing)|decision|agree(?:d|ment)?|approv(?:ed|e|al)|finali[sz](?:ed|e)|conclud(?:ed|e)|confirm(?:ed|s)?)\b", 3.0),
    (r"\b(action(?: items?)?|todo|to-do|to do|next steps?|follow[- ]?ups?|assign(?:ed|ee)?|owner|responsible)\b", 3.0),
    (r"\b(will|shall|must|needs? to|needed to|has to|have to|should|going to|plans? to|planned to)\b", 2.0),
    (r"\b(deadline|due|asap|before|by (?:eod|eow|end of|tomorrow|today|monday|tuesday|wednesday|thursday|friday|next week|this week))\b", 2.5),
    (r"\b(block(?:ed|er|ers)|issue|risk|delay(?:ed)?|problem|bug|fail(?:ed|ing|ure)|concern)\b", 2.0),
    (r"\b(complet(?:ed|e)|finish(?:ed)?|done|releas(?:ed|e)|deploy(?:ed|ment)?|ship(?:ped)?|launch(?:ed)?|merged|resolved|fixed|implemented)\b", 1.5),
    (r"\b(started|working on|in progress|update|status|demo|review(?:ed)?|presented|proposed|suggest(?:ed|ion)?)\b", 1.0),
]
_CUES = [(re.compile(p, re.I), w) for p, w in _CUES]
_DATEISH = re.compile(
    r"\b(\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}"
    r"|\d{1,2}(?:st|nd|rd|th)? (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|\d{1,2}(?::\d{2})? ?(?:am|pm)|\d+%?)\b", re.I)
_FILLER = re.compile(
    r"^(?:so|also|then|and|but|ok(?:ay)?|well|basically|actually|just|next|firstly|first|finally|overall|in summary"
    r"|we (?:also )?(?:discussed|talked about|spoke about|went through)(?: that| about)?"
    r"|(?:the )?team (?:discussed|talked about)(?: that)?)[\s,:-]+", re.I)


def _words(s):
    return [w for w in re.findall(r"[a-z0-9']+", s.lower()) if w not in _STOP and len(w) > 2]


def tidy_point(s, max_words=22):
    s = strip_bullet(s)
    for _ in range(3):
        s2 = _FILLER.sub("", s)
        if s2 == s:
            break
        s = s2
    s = re.sub(r"\s+", " ", s).strip(" -:;,.")
    words = s.split()
    if len(words) > max_words:
        head = " ".join(words[:max_words])
        cut = max(head.rfind(", "), head.rfind("; "), head.rfind(" - "))
        if cut > len(head) * 0.5:
            head = head[:cut]
        s = head.rstrip(" ,;-")
    return s[:1].upper() + s[1:] if s else s


def extractive_pointers(notes, max_points=10):
    cands = [c for c in sentences(notes) if len(c.split()) >= 3]
    if not cands:
        return []
    if len(cands) <= 3:
        return [p for p in (tidy_point(c) for c in cands) if p]

    freq = Counter(w for c in cands for w in set(_words(c)))
    top = max(freq.values()) or 1
    scored = []
    for i, c in enumerate(cands):
        ws = _words(c)
        centrality = (sum(freq[w] for w in ws) / len(ws) / top) if ws else 0.0
        cue = sum(weight for rx, weight in _CUES if rx.search(c))
        score = min(cue, 6.0) + 1.5 * centrality
        if _DATEISH.search(c):
            score += 0.8
        if i == 0:
            score += 0.6
        elif i == 1:
            score += 0.3
        n = len(c.split())
        if n > 40:
            score -= 1.0
        if n < 4:
            score -= 2.0
        scored.append((score, i))
    k = max(3, min(max_points, round(len(cands) * 0.55)))
    keep = sorted(i for _, i in sorted(scored, reverse=True)[:k])
    out, seen = [], set()
    for i in keep:
        p = tidy_point(cands[i])
        if p and p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return out


# ---------------------------------------------------------------- the model-backed engine

def chunk_by_tokens(sents, count, limit):
    chunks, cur, n = [], [], 0
    for s in sents:
        c = count(s)
        if cur and n + c > limit:
            chunks.append(" ".join(cur))
            cur, n = [], 0
        cur.append(s)
        n += c
    if cur:
        chunks.append(" ".join(cur))
    return chunks


class Pointerizer:
    def __init__(self):
        self.mode = "extractive"
        self.device = "cpu"
        self.error = None
        self.tok = None
        self.model = None
        self.load()

    def load(self):
        self.mode, self.error, self.tok, self.model = "extractive", None, None, None
        try:
            import torch
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        except Exception as e:  # not installed
            self.error = f"PyTorch/Transformers not available ({type(e).__name__}); using the basic summarizer."
            return
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        finetuned = (MODEL_DIR / "config.json").exists()
        name = str(MODEL_DIR) if finetuned else BASE_MODEL
        try:
            # local_files_only: never reaches for the internet while running
            self.tok = AutoTokenizer.from_pretrained(name, local_files_only=True)
            self.model = AutoModelForSeq2SeqLM.from_pretrained(name, local_files_only=True).to(self.device).eval()
            self.mode = "finetuned" if finetuned else "zero-shot"
        except Exception as e:
            self.tok = self.model = None
            self.error = (
                f"Model '{name}' is not on this computer yet. Run `python engine.py --download` once "
                f"(needs internet one time). Using the basic summarizer meanwhile. ({type(e).__name__})"
            )

    def info(self):
        return {"mode": self.mode, "device": self.device, "base_model": BASE_MODEL, "error": self.error}

    def _generate(self, text):
        import torch
        prompt = PROMPT.format(notes=text)
        enc = self.tok(prompt, return_tensors="pt", truncation=True, max_length=512).to(self.device)
        with torch.no_grad():
            out = self.model.generate(**enc, max_new_tokens=200, num_beams=4, no_repeat_ngram_size=3, early_stopping=True)
        return self.tok.decode(out[0], skip_special_tokens=False)

    def pointers(self, notes, max_points=12):
        notes = notes.strip()
        if not notes:
            return []
        if self.model is None:
            return extractive_pointers(notes, max_points)
        sents = sentences(notes)
        count = lambda s: len(self.tok(s, add_special_tokens=False).input_ids)  # noqa: E731
        points, seen = [], set()
        for chunk in chunk_by_tokens(sents, count, 380):
            for p in split_pointers(self._generate(chunk)):
                if p.lower() not in seen:
                    seen.add(p.lower())
                    points.append(p)
        return points[:max_points] if points else extractive_pointers(notes, max_points)


def _download():
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    print(f"Downloading {BASE_MODEL} once (about 1 GB for flan-t5-base). After this it works offline.")
    AutoTokenizer.from_pretrained(BASE_MODEL)
    AutoModelForSeq2SeqLM.from_pretrained(BASE_MODEL)
    print("Done. You can now run the server offline.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Try the pointer engine from the command line.")
    ap.add_argument("text", nargs="?", help="meeting minutes (or use --file)")
    ap.add_argument("--file", help="read minutes from a text file")
    ap.add_argument("--download", action="store_true", help="download the open base model once, then exit")
    a = ap.parse_args()
    if a.download:
        _download()
        sys.exit(0)
    body = Path(a.file).read_text(encoding="utf-8") if a.file else (a.text or sys.stdin.read())
    pz = Pointerizer()
    print(f"[mode: {pz.mode} on {pz.device}]" + (f"\n[{pz.error}]" if pz.error else ""))
    for p in pz.pointers(body):
        print("-", p)
