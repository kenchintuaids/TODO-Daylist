import { useEffect, useRef, useState } from "react";
import { daysInMonth, monthLabel, monthOf, pad, parseKey, WEEKDAY_LETTER } from "../lib/dates.js";
import { habitsOn, isMarked, newNotebook } from "../lib/model.js";
import "./bookshelf.css";

function ShelfClock({ clock }) {
  const time = new Date(clock);
  const minutes = time.getMinutes();
  return (
    <time className="shelf-clock" aria-label={time.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}>
      {Array.from({ length: 12 }, (_, i) => {
        const angle = (i + 1) * Math.PI / 6;
        return <span aria-hidden="true" key={i} style={{ left: (50 + 39 * Math.sin(angle)) + "%", top: (50 - 39 * Math.cos(angle)) + "%" }}>{i + 1}</span>;
      })}
      <i className="hour-hand" style={{ rotate: (time.getHours() * 30 + minutes / 2) + "deg" }} />
      <i className="minute-hand" style={{ rotate: (minutes * 6) + "deg" }} />
    </time>
  );
}

export default function Bookshelf({ data, today, clock, onOpen, onCreate, returnTo }) {
  const [pulling, setPulling] = useState(null);
  const timer = useRef(null);
  const scene = useRef(null);
  const dialog = useRef(null);
  useEffect(() => {
    if (returnTo) scene.current?.querySelector('[data-book="' + returnTo + '"]')?.focus({ preventScroll: true });
    return () => clearTimeout(timer.current);
  }, [returnTo]);

  function open(id, date) {
    if (timer.current !== null) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      onOpen(id, date);
      return;
    }
    setPulling(id);
    timer.current = setTimeout(() => onOpen(id, date), 400);
  }

  const pending = [
    ...habitsOn(data.habits, today).filter(h => !isMarked(data.marks, today, h.id)).map(h => h.name),
    ...data.tasks.filter(t => t.date === today && !t.done).map(t => t.title),
  ];
  const month = monthOf(today);
  const firstWeekday = parseKey(month + "-01").getDay();
  return (
    <main className="shelf-scene" aria-label="Bookshelf" ref={scene}>
      <div className="shelf-desk">
        <button className="shelf-todo" data-book="todo" onClick={() => onOpen("today", today)} aria-label="Open to-do planner">
          <strong>To do</strong>
          <span className="todo-lines">
            {pending.slice(0, 3).map((label, i) => <span key={i}>□ {label}</span>)}
            {!pending.length && <span>No tasks due today</span>}
          </span>
          <small>Open planner <span aria-hidden="true">↗</span></small>
        </button>
        <ShelfClock clock={clock} />
        <div className="shelf-calendar" role="group" aria-label="Open a date in Plan">
          <strong>{monthLabel(month)}</strong>
          <div className="shelf-month">
            {WEEKDAY_LETTER.map((day, i) => <b key={i} aria-hidden="true">{day}</b>)}
            {Array.from({ length: daysInMonth(month) }, (_, i) => {
              const date = month + "-" + pad(i + 1);
              return <button key={date} aria-label={"Open Plan for " + date} aria-current={date === today ? "date" : undefined}
                style={i === 0 ? { gridColumnStart: firstWeekday + 1 } : undefined} onClick={() => onOpen("planner", date)}>{i + 1}</button>;
            })}
          </div>
        </div>
      </div>
      <section className="notebook-shelf" aria-labelledby="notebooks-title">
        <header className="shelf-toolbar">
          <h2 id="notebooks-title">My notebooks</h2>
          <button className="btn ink" onClick={() => dialog.current.showModal()}>+ New notebook</button>
        </header>
        <div className="shelf-row">
          {data.notebooks.map(({id, title, type}) => (
            <button key={id} type="button" className={"shelf-book" + (id === pulling ? " pulling" : "")}
              data-book={id} data-type={type} title={title} aria-label={"Open " + title + " notebook"} onClick={() => open(id)}>
              <strong>{title}</strong><i className="spine-mark" aria-hidden="true" />
            </button>
          ))}
        </div>
      </section>
      <dialog ref={dialog} className="create-book" aria-labelledby="create-title">
        <form onSubmit={e => {
          e.preventDefault();
          const form = e.currentTarget;
          const title = form.elements.title.value.trim();
          if (!title) { form.elements.title.focus(); return; }
          const book = newNotebook(title, form.elements.kind.value);
          dialog.current.close();
          onCreate(book);
        }}>
          <h2 id="create-title">New notebook</h2>
          <label>Name<input name="title" className="field" required autoFocus maxLength={80} placeholder="Notebook name" /></label>
          <div className="type-field"><label htmlFor="notebook-kind">Type</label><select id="notebook-kind" name="kind" className="field"><option value="notes">Notes book</option><option value="journal">Daily journal</option></select></div>
          <div className="row"><button type="button" className="btn" onClick={() => dialog.current.close()}>Cancel</button><button className="btn ink">Create notebook</button></div>
        </form>
      </dialog>
    </main>
  );
}
