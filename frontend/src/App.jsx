import { useEffect, useState } from "react";

const API = import.meta.env.VITE_API_URL || "http://localhost:8000";
const EMPTY = { date: "", doctor: "", medicines: "", allergies: "", symptoms: "" };

// One place for all server calls, so every error becomes a readable message.
async function api(path, options) {
  let res;
  try {
    res = await fetch(API + path, options);
  } catch {
    throw new Error("Cannot reach the backend. Is it running on port 8000?");
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (typeof body.detail === "string") throw new Error(body.detail);
    throw new Error("Please check the date and the other fields.");
  }
  return body;
}

export default function App() {
  const [form, setForm] = useState(EMPTY);
  const [unknown, setUnknown] = useState([]);
  const [view, setView] = useState({ records: [], alerts: [] });
  const [note, setNote] = useState(null);
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState(null);
  const [closed, setClosed] = useState({});

  const say = (text, type = "info") => setNote({ text, type });

  async function load() {
    try {
      setView(await api("/timeline"));
    } catch (e) {
      say(e.message, "error");
    }
  }
  useEffect(() => { load(); }, []);

  async function upload(e) {
    const file = e.target.files[0];
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    setBusy(true);
    say("Reading the prescription...");
    try {
      const r = await api("/upload", { method: "POST", body });
      setForm({
        date: r.date,
        doctor: r.doctor,
        medicines: [...r.medicines.map(m => m.brand), ...r.unknown_medicines].join(", "),
        allergies: r.allergies.join(", "),
        symptoms: r.symptoms.join(", "),
      });
      setUnknown(r.unknown_medicines);
      if (r.warning) say(r.warning, "warn");
      else say("Check every field. Fix any mistake, then confirm and save.", "info");
    } catch (err) {
      say(err.message, "error");
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  async function save() {
    if (!form.date || !form.doctor.trim()) {
      say("Add the date and the doctor's name first.", "warn");
      return;
    }
    setBusy(true);
    try {
      await api("/records", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      setForm(EMPTY);
      setUnknown([]);
      say("Saved. Alerts and timeline are updated.", "ok");
      await load();
    } catch (err) {
      say(err.message, "error");
    } finally {
      setBusy(false);
    }
  }

  async function demo() {
    try {
      await api("/seed", { method: "POST" });
      say("Demo patient loaded: 3 prescriptions from 3 doctors.", "ok");
      await load();
    } catch (err) {
      say(err.message, "error");
    }
  }

  async function clearAll() {
    if (!window.confirm("Delete all records?")) return;
    try {
      await api("/records", { method: "DELETE" });
      say("All records cleared.", "info");
      await load();
    } catch (err) {
      say(err.message, "error");
    }
  }

  async function remove(id) {
    if (!window.confirm("Remove this prescription record?")) return;
    try {
      await api(`/records/${id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      say(err.message, "error");
    }
  }

  async function openReport() {
    try {
      const r = await api("/summary");
      setReport(r.text);
    } catch (err) {
      say(err.message, "error");
    }
  }

  function download() {
    const url = URL.createObjectURL(new Blob([report], { type: "text/plain" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "medtrace-summary.txt";
    a.click();
    URL.revokeObjectURL(url);
  }

  const stillUnknown = unknown.filter(u => form.medicines.toLowerCase().includes(u));
  const count = level => view.alerts.filter(a => a.level === level).length;
  const set = key => e => setForm({ ...form, [key]: e.target.value });

  return (
    <>
      <div className="app">
        <header className="top">
          <div>
            <h1>MedTrace AI</h1>
            <p className="tagline">Each doctor sees one prescription. MedTrace sees the whole patient.</p>
          </div>
          <div className="actions">
            <button className="btn ghost" onClick={demo}>Load demo data</button>
            <button className="btn ghost" onClick={clearAll}>Clear all</button>
          </div>
        </header>

        <p className="disclaimer">
          For doctor review only. MedTrace flags possible risks and does not diagnose or change treatment.
        </p>

        {note && (
          <p className={`note ${note.type}`} role="status">{note.text}</p>
        )}

        <div className="columns">
          <section className="column">
            <div className="card">
              <h2><span className="step">1</span> Upload a prescription</h2>
              <label className="drop">
                <input type="file" accept="image/*,.pdf" onChange={upload} disabled={busy} />
                <span>{busy ? "Working..." : "Choose an image or PDF"}</span>
              </label>
              <p className="hint">Printed prescriptions work best. Nothing is analysed until you confirm.</p>
            </div>

            <div className="card">
              <h2><span className="step">2</span> Confirm details</h2>
              <div className="fields">
                <label>Date
                  <input type="date" value={form.date} onChange={set("date")} />
                </label>
                <label>Doctor
                  <input value={form.doctor} placeholder="Dr. Name" onChange={set("doctor")} />
                </label>
                <label>Medicines (comma separated)
                  <input value={form.medicines} placeholder="Dolo, Combiflam" onChange={set("medicines")} />
                </label>
                {stillUnknown.length > 0 && (
                  <p className="warnline">
                    Not recognised: <b>{stillUnknown.join(", ")}</b>. Fix the spelling, or it will be saved as
                    "not checked".
                  </p>
                )}
                <label>Allergies
                  <input value={form.allergies} placeholder="penicillin" onChange={set("allergies")} />
                </label>
                <label>Symptoms
                  <input value={form.symptoms} placeholder="swelling, fever" onChange={set("symptoms")} />
                </label>
              </div>
              <button className="btn primary" onClick={save} disabled={busy}>
                Confirm and save
              </button>
            </div>
          </section>

          <section className="column">
            <div className="card">
              <div className="row">
                <h2><span className="step">3</span> Alerts for doctor review</h2>
                <button className="btn ghost small" onClick={openReport} disabled={view.records.length === 0}>
                  Doctor summary
                </button>
              </div>

              {view.alerts.length > 0 && (
                <p className="counts">
                  {count("high") > 0 && <b className="c-high">{count("high")} high</b>}
                  {count("medium") > 0 && <b className="c-medium">{count("medium")} medium</b>}
                  {count("info") > 0 && <b className="c-info">{count("info")} not checked</b>}
                </p>
              )}
              {view.alerts.length === 0 && (
                <p className="empty">
                  {view.records.length === 0
                    ? "Add a prescription or load the demo data to see alerts."
                    : "No risks found in these records."}
                </p>
              )}

              {view.alerts.map(a => {
                const isOpen = !closed[a.title];
                return (
                  <article key={a.title} className={`alert ${a.level}`}>
                    <button
                      className="alert-head"
                      aria-expanded={isOpen}
                      onClick={() => setClosed({ ...closed, [a.title]: isOpen })}
                    >
                      <span className="badge">{a.level === "info" ? "NOT CHECKED" : a.level.toUpperCase()}</span>
                      <span className="title">{a.title}</span>
                      <span className="chev">{isOpen ? "−" : "+"}</span>
                    </button>
                    {isOpen && (
                      <div className="alert-body">
                        <p><b>Why:</b> {a.why}</p>
                        <p className="src"><b>Source:</b> {a.ref}</p>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>

            <div className="card">
              <h2>Patient timeline</h2>
              {view.records.length === 0 && <p className="empty">No records yet.</p>}
              <ol className="timeline">
                {view.records.map(r => (
                  <li key={r.id}>
                    <div className="row">
                      <div>
                        <b>{r.date}</b> <span className="doc">{r.doctor}</span>
                      </div>
                      <button className="link" onClick={() => remove(r.id)}>Remove</button>
                    </div>
                    <div className="chips">
                      {r.medicines.map(m => (
                        <span key={m} className={r.unknown.includes(m) ? "chip warn" : "chip med"}>{m}</span>
                      ))}
                      {r.symptoms.map(s => <span key={s} className="chip sym">{s}</span>)}
                      {r.allergies.map(a => <span key={a} className="chip alg">allergy: {a}</span>)}
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          </section>
        </div>
      </div>

      {report && (
        <div className="overlay" onClick={() => setReport(null)}>
          <div className="modal" onClick={e => e.stopPropagation()}>
            <pre>{report}</pre>
            <div className="modal-actions">
              <button className="btn primary" onClick={() => window.print()}>Print</button>
              <button className="btn ghost" onClick={download}>Download .txt</button>
              <button className="btn ghost" onClick={() => setReport(null)}>Close</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}