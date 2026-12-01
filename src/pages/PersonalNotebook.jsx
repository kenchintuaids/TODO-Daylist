import { useState } from "react";
import { addDays } from "../lib/dates.js";

export default function PersonalNotebook({ book, today, update, flip }) {
  const journal = book.type === "journal";
  const [date, setDate] = useState(today);
  const [page, setPage] = useState(0);
  const key = journal ? date : page;

  function editPages(edit) {
    update(data => ({
      ...data, notebooks: data.notebooks.map(b => b.id === book.id ? { ...b, pages: edit(b.pages) } : b),
    }));
  }
  function navigate(step) {
    flip(step < 0 ? "prev" : "next", () => {
      if (journal) setDate(addDays(date, step));
      else setPage(page + step);
    });
  }
  function write(text) {
    editPages(pages => {
      const next = journal ? { ...pages } : [...pages];
      next[key] = text;
      return next;
    });
  }
  return <section className="personal-notebook">
    <h2>{book.title}</h2>
    <div className="datenav">
      <button className="btn sm" disabled={!journal && page === 0} onClick={() => navigate(-1)} aria-label="Previous page">←</button>
      {journal ? <input aria-label="Journal date" type="date" value={date} onChange={e => {
        const next = e.target.value;
        if (next) flip(next < date ? "prev" : "next", () => setDate(next));
      }} /> : <span>Page {page + 1} of {book.pages.length}</span>}
      <button className="btn sm" disabled={!journal && page + 1 >= book.pages.length} onClick={() => navigate(1)} aria-label="Next page">→</button>
      {!journal && <button className="btn sm" onClick={() => flip("next", () => {
        editPages(pages => [...pages, ""]);
        setPage(book.pages.length);
      })}>+ Add page</button>}
    </div>
    <textarea key={key} className="minutes-input notebook-writing" aria-label={journal ? "Journal entry" : "Note text"}
      placeholder={journal ? "Write today’s entry…" : "Write a note…"} value={book.pages[key] || ""} onChange={e => write(e.target.value)} />
  </section>;
}
