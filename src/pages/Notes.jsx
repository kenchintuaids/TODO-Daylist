import { useCallback, useEffect, useRef, useState } from "react";
import { Box, ConfirmBtn } from "../components/ui.jsx";
import { shortDate } from "../lib/dates.js";
import { makeId } from "../lib/model.js";
import { basicPointers } from "../lib/pointers.js";
import { DEFAULT_URL, getUrl, health, makePointers, reloadModel, savePair, setUrl } from "../lib/notesApi.js";

const MODE_LABEL = {
  finetuned: "your own trained model",
  "zero-shot": "the base model (not trained on your notes yet)",
  extractive: "the basic summarizer (no model installed yet)",
  browser: "the basic summarizer in this browser",
};
const asBullets = (pts) => pts.map((p) => `- ${p}`).join("\n");
const unreachable = (e) => e instanceof TypeError || (e && e.name === "AbortError");

async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { return false; }
}

export default function Notes({ data, update, today }) {
  const titleInput = useRef(null);
  const [server, setServer] = useState({ state: "checking" });
  const [title, setTitle] = useState("");
  const [date, setDate] = useState(today);
  const [text, setText] = useState("");
  const [points, setPoints] = useState(null);
  const [source, setSource] = useState("");
  const [busy, setBusy] = useState(false);
  const [teach, setTeach] = useState(true);
  const [msg, setMsg] = useState("");
  const [open, setOpen] = useState(null);
  const [showAddr, setShowAddr] = useState(false);
  const [addr, setAddr] = useState(getUrl());
  const notes = data.notes || [];
  const online = server.state === "on";

  const load = useCallback(async () => {
    try { setServer({ state: "on", ...(await health()) }); } catch { setServer({ state: "off" }); }
  }, []);
  useEffect(() => {
    let off = false;
    health().then((h) => { if (!off) setServer({ state: "on", ...h }); }).catch(() => { if (!off) setServer({ state: "off" }); });
    return () => { off = true; };
  }, []);
  const recheck = () => { setServer({ state: "checking" }); load(); };

  async function generate() {
    const body = text.trim();
    if (!body) return;
    setBusy(true);
    setMsg("");
    const fallback = (note) => {
      const p = basicPointers(body);
      setPoints(p.length ? p : [""]);
      setSource("browser");
      if (note) setMsg(note);
    };
    if (!online) fallback();
    else {
      try {
        const r = await makePointers(body);
        setPoints(r.pointers.length ? r.pointers : [""]);
        setSource(r.mode);
      } catch (e) {
        if (unreachable(e)) { setServer({ state: "off" }); fallback("Lost contact with the notes model, so I used the basic summarizer in the browser."); }
        else setMsg(e.message);
      }
    }
    setBusy(false);
  }

  async function save() {
    const pts = points.map((p) => p.trim()).filter(Boolean);
    const body = text.trim();
    if (!pts.length || !body) return;
    const note = { id: makeId(), title: title.trim() || "Untitled meeting", date, text: body, pointers: pts, createdAt: new Date().toISOString() };
    update((d) => ({ ...d, notes: [note, ...(d.notes || [])] }));
    let extra = "";
    if (teach && online) {
      if (body.length < 20) extra = " (Too short to use as a training example.)";
      else {
        try {
          const r = await savePair(body, pts);
          extra = ` ${r.pairs} training example${r.pairs === 1 ? "" : "s"} now saved on your computer.`;
          load();
        } catch { extra = " (Couldn't reach the model to save a training example.)"; }
      }
    }
    setMsg(`Saved to your notebook.${extra}`);
    setTitle(""); setText(""); setPoints(null); setDate(today);
  }

  const edit = (i, v) => setPoints((p) => p.map((x, j) => (j === i ? v : x)));
  const drop = (i) => setPoints((p) => (p.length > 1 ? p.filter((_, j) => j !== i) : [""]));
  const doCopy = async (pts) => setMsg((await copy(asBullets(pts))) ? "Copied to the clipboard." : "Couldn't copy. Select the text and copy it by hand.");
  const doReload = async () => {
    setMsg("");
    try { await reloadModel(); setMsg("Model reloaded."); } catch (e) { setMsg(e.message); }
    load();
  };

  return (
    <div>
      <p className="muted small" style={{ margin: "0 0 4px" }}>
        Paste the minutes of a meeting and get short pointers. Everything stays on this computer.
      </p>

      {server.state === "checking" && <p className="small faint">Looking for the notes model on this computer…</p>}
      {server.state === "on" && (
        <div className="note">
          <div className="row">
            <span className="tag ink">model running</span>
            <span>Using {MODE_LABEL[server.mode] || server.mode} ({server.device}).</span>
          </div>
          <div style={{ marginTop: 6 }}>
            {server.pairs} training example{server.pairs === 1 ? "" : "s"} saved.{" "}
            {server.ready_to_train
              ? "That's enough to train: run python train.py in the notes-model folder, then press Reload model."
              : `Aim for ${server.train_at} before you train.`}
          </div>
          {server.error && <div className="small faint" style={{ marginTop: 6 }}>{server.error}</div>}
          <div className="row" style={{ marginTop: 8 }}>
            <button className="btn sm" onClick={doReload}>Reload model</button>
            <button className="btn link sm" onClick={recheck}>Check again</button>
          </div>
        </div>
      )}
      {server.state === "off" && (
        <div className="note">
          The notes model isn't running on this computer, so Make pointers will use a basic summarizer in the browser.
          To use your own model, double-click <code>start-notes-model.bat</code> in the notes-model folder, then press Check again.
          If Chrome asks whether this site may connect to devices on your network, choose Allow.
          <div className="row" style={{ marginTop: 8 }}>
            <button className="btn sm" onClick={recheck}>Check again</button>
            <button className="btn link sm" onClick={() => setShowAddr(!showAddr)}>Change address</button>
          </div>
          {showAddr && (
            <div className="row" style={{ marginTop: 8 }}>
              <input className="field sm grow" value={addr} onChange={(e) => setAddr(e.target.value)} aria-label="Notes model address" />
              <button className="btn sm" onClick={() => { setUrl(addr); setAddr(getUrl()); recheck(); }}>Save</button>
              <button className="btn link sm" onClick={() => { setUrl(""); setAddr(DEFAULT_URL); recheck(); }}>Reset</button>
            </div>
          )}
        </div>
      )}

      <div className="h2">New minutes</div>
      <div className="row" style={{ marginBottom: 10 }}>
        <input ref={titleInput} className="field grow" style={{ minWidth: 180 }} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Meeting title, e.g. Weekly sync" aria-label="Meeting title" />
        <input type="date" className="field sm" style={{ width: "auto" }} value={date} onChange={(e) => setDate(e.target.value)} aria-label="Meeting date" />
      </div>
      <textarea className="minutes-input" rows={9} value={text} onChange={(e) => setText(e.target.value)}
        placeholder="Paste or type the minutes of the meeting here" aria-label="Minutes of the meeting" />
      <div className="row" style={{ marginTop: 12 }}>
        <button className="btn ink" onClick={generate} disabled={busy || !text.trim()}>{busy ? "Working…" : "Make pointers"}</button>
        {(text || points) && <button className="btn link" onClick={() => { setText(""); setPoints(null); setMsg(""); }}>Clear</button>}
      </div>
      {msg && <p className="note" style={{ marginTop: 12 }}>{msg}</p>}

      {points && (
        <>
          <div className="h2">Pointers</div>
          <p className="small muted" style={{ margin: "6px 0 0" }}>
            Made by {MODE_LABEL[source] || source}. Fix anything that's off, then save.
          </p>
          {points.map((p, i) => (
            <div key={i} className="item">
              <span className="faint">-</span>
              <input className="field grow" value={p} onChange={(e) => edit(i, e.target.value)} aria-label={`Pointer ${i + 1}`} />
              <button className="btn sm" onClick={() => drop(i)} aria-label={`Remove pointer ${i + 1}`}>x</button>
            </div>
          ))}
          <div className="row" style={{ marginTop: 12 }}>
            <button className="btn sm" onClick={() => setPoints((p) => [...p, ""])}>Add a pointer</button>
            <button className="btn sm" onClick={() => doCopy(points.map((p) => p.trim()).filter(Boolean))}>Copy</button>
          </div>
          <div className="row" style={{ marginTop: 14 }}>
            <Box on={teach && online} disabled={!online} onClick={() => setTeach(!teach)} label="Teach the model with my edits" />
            <span className={online ? "" : "faint"}>Teach the model with my edits{online ? "" : " (needs the model running)"}</span>
          </div>
          <div className="row" style={{ marginTop: 14 }}>
            <button className="btn ink" onClick={save} disabled={!points.some((p) => p.trim())}>Save to notebook</button>
          </div>
        </>
      )}

      <div className="h2">Saved minutes</div>
      {notes.length === 0 && <div className="empty">Nothing saved yet. Your pointers will be kept here.</div>}
      {notes.map((n) => (
        <div key={n.id}>
          <div className={`item${open === n.id ? " open" : ""}`}>
            <div className="t pick" onClick={() => setOpen(open === n.id ? null : n.id)}>{n.title}</div>
            <span className="tag">{shortDate(n.date)}</span>
            <span className="tag">{n.pointers.length} pointers</span>
          </div>
          {open === n.id && (
            <div className="drawer">
              <div>{n.pointers.map((p, i) => <div key={i} style={{ padding: "2px 0" }}>- {p}</div>)}</div>
              <div className="minutes-text">{n.text}</div>
              <div className="row">
                <button className="btn sm" onClick={() => doCopy(n.pointers)}>Copy pointers</button>
                <button className="btn sm" onClick={() => { setTitle(n.title); setDate(n.date); setText(n.text); setPoints(n.pointers); setSource(""); setMsg("Loaded. Change what you like and save it as new."); titleInput.current?.focus(); }}>Edit as new</button>
                <ConfirmBtn onConfirm={() => update((d) => ({ ...d, notes: (d.notes || []).filter((x) => x.id !== n.id) }))}>Delete</ConfirmBtn>
              </div>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
