// First-run setup, five steps.
import { useEffect, useState } from "react";
import { Builder, post } from "./builder.jsx";

const STEPS = ["Your computer", "Your CV", "What you want", "Telegram", "Finish"];
const FEEDS = { remotive: "Remotive", remoteok: "Remote OK", arbeitnow: "Arbeitnow", jobicy: "Jobicy", himalayas: "Himalayas", weworkremotely: "We Work Remotely" };
const BOARDS = { smartrecruiters: "SmartRecruiters", greenhouse: "Greenhouse", lever: "Lever", ashby: "Ashby" };
const MOROCCO = { country: "ma", prefer: "morocco, maroc, casablanca, rabat, ben guerir, marrakech, tanger", companies: "Devoteam, ALTEN" };

const list = (text) => text.split(",").map((s) => s.trim()).filter(Boolean);

function Text({ label, hint, value, onChange, area }) {
  const Tag = area ? "textarea" : "input";
  return (
    <label className="field">
      <span>{label}{hint ? <small> {hint}</small> : null}</span>
      <Tag value={value} rows={area ? 3 : undefined} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

function Import({ onDraft }) {
  const [text, setText] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const read = async () => {
    setBusy(true);
    setStatus("Reading your CV. About a minute.");
    try {
      onDraft((await post("/api/setup/import", { text })).profile);
      setStatus("Filled in below. Check every line, then save.");
    } catch (e) {
      setStatus(e.message);
    }
    setBusy(false);
  };
  return (
    <details className="card panel">
      <summary>Already have a CV? Paste its text and let Claude fill the form</summary>
      <Text label="CV text" area value={text} onChange={setText} />
      <div className="card-actions">
        <button type="button" className="button primary" disabled={busy || text.length < 80} onClick={read}>Fill from my CV</button>
        <span className="meta" role="status">{status}</span>
      </div>
    </details>
  );
}

function Preferences({ initial, onSaved }) {
  const [f, setF] = useState(() => ({
    wants: initial.wants,
    include: initial.include_title.join(", "),
    exclude: initial.exclude_title.join(", "),
    prefer: (initial.prefer_location || []).join(", "),
    country: initial.country || "",
    junior: initial.junior_only !== false,
    min: initial.min_score,
    feeds: Object.fromEntries(Object.keys(FEEDS).map((k) => [k, !!initial.sources[k]])),
    boards: Object.fromEntries(Object.keys(BOARDS).map((k) => [k, (initial.sources[k] || []).join(", ")])),
  }));
  const [status, setStatus] = useState("");
  const set = (key) => (value) => setF((old) => ({ ...old, [key]: value }));
  const morocco = () => setF((old) => ({
    ...old, country: MOROCCO.country, prefer: MOROCCO.prefer,
    boards: { ...old.boards, smartrecruiters: MOROCCO.companies },
  }));
  const save = async () => {
    try {
      await post("/api/setup/config", {
        config: {
          wants: f.wants, include_title: list(f.include), exclude_title: list(f.exclude),
          prefer_location: list(f.prefer), country: f.country, junior_only: f.junior, min_score: Number(f.min),
          sources: { ...f.feeds, ...Object.fromEntries(Object.entries(f.boards).map(([k, v]) => [k, list(v)])) },
        },
      });
      onSaved();
    } catch (e) {
      setStatus(e.message);
    }
  };
  return (
    <div className="card panel">
      <Text label="Describe the job you want" hint="role, level, where you can work" area value={f.wants} onChange={set("wants")} />
      <Text label="Only titles containing one of" hint="commas" area value={f.include} onChange={set("include")} />
      <Text label="Never titles containing" hint="commas" area value={f.exclude} onChange={set("exclude")} />
      <label className="check"><input type="checkbox" checked={f.junior} onChange={(e) => set("junior")(e.target.checked)} /> Junior and internship roles only, where a board says the level</label>
      <label className="field"><span>Lowest score worth telling you about, out of 100</span>
        <input type="number" min="0" max="100" value={f.min} onChange={(e) => set("min")(e.target.value)} />
      </label>
      <h3>Where to look</h3>
      <div className="checks">
        {Object.entries(FEEDS).map(([key, name]) => (
          <label key={key} className="check">
            <input type="checkbox" checked={f.feeds[key]} onChange={(e) => set("feeds")({ ...f.feeds, [key]: e.target.checked })} /> {name}
          </label>
        ))}
      </div>
      <div className="card-actions">
        <button type="button" className="button soft" onClick={morocco}>Add companies hiring in Morocco</button>
      </div>
      <div className="pair">
        <Text label="Your country code" hint="two letters" value={f.country} onChange={set("country")} />
        <Text label="Score these places first" hint="commas" value={f.prefer} onChange={set("prefer")} />
        {Object.entries(BOARDS).map(([key, name]) => (
          <Text key={key} label={`${name} companies`} hint="commas" value={f.boards[key]} onChange={(v) => set("boards")({ ...f.boards, [key]: v })} />
        ))}
      </div>
      <div className="card-actions">
        <button type="button" className="button primary" onClick={save}>Save and continue</button>
        <span className="warning" role="alert">{status}</span>
      </div>
    </div>
  );
}

function TelegramStep({ connected, onDone }) {
  const [token, setToken] = useState("");
  const [bot, setBot] = useState("");
  const [who, setWho] = useState("");
  const [status, setStatus] = useState("");
  const call = async (body, then) => {
    try {
      setStatus("");
      then(await post("/api/setup/telegram", body));
    } catch (e) {
      setStatus(e.message);
    }
  };
  if (connected) {
    return (
      <div className="card panel">
        <p>Telegram is connected. Run <code>joblander run</code> to get alerts on your phone.</p>
        <div className="card-actions"><button type="button" className="button primary" onClick={onDone}>Continue</button></div>
      </div>
    );
  }
  return (
    <div className="card panel">
      <p>Optional. In Telegram, message <b>@BotFather</b>, send <code>/newbot</code> and paste the token it gives you.</p>
      <label className="field"><span>Bot token</span>
        <input type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} />
      </label>
      {bot ? <p>Now open <a href={`https://t.me/${bot}`} target="_blank" rel="noreferrer">t.me/{bot}</a>, press Start, then check.</p> : null}
      {who ? <p>Found a message from <b>{who}</b>. Is that you?</p> : null}
      <div className="card-actions">
        {!bot ? <button type="button" className="button primary" disabled={!token} onClick={() => call({ step: "start", token }, (r) => { setBot(r.bot); setToken(""); })}>Check token</button> : null}
        {bot && !who ? <button type="button" className="button primary" onClick={() => call({ step: "find" }, (r) => r.who ? setWho(r.who) : setStatus("No message yet. Press Start in the chat first."))}>I pressed Start</button> : null}
        {who ? <button type="button" className="button primary" onClick={() => call({ step: "confirm" }, onDone)}>Yes, that is me</button> : null}
        <button type="button" className="button ghost" onClick={onDone}>Skip for now</button>
      </div>
      <p className="warning" role="alert">{status}</p>
    </div>
  );
}

export function Wizard() {
  const [info, setInfo] = useState(null);
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState(null);
  const [error, setError] = useState("");

  const load = () => fetch("/api/setup").then((r) => r.json()).then(setInfo).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  if (!info) return <p className="meta">{error || "Checking..."}</p>;
  const next = () => { load(); setStep((s) => Math.min(s + 1, STEPS.length - 1)); window.scrollTo(0, 0); };
  const scan = async () => {
    await post("/api/action", { action: "scan" });
    location.href = "/#matches";
    location.reload();
  };

  return (
    <div className="wizard">
      <ol className="steps">
        {STEPS.map((name, i) => (
          <li key={name}>
            <button type="button" aria-current={i === step ? "step" : undefined} disabled={i > 1 && !info.hasProfile} onClick={() => setStep(i)}>{name}</button>
          </li>
        ))}
      </ol>
      {step === 0 ? (
        <div className="card panel">
          {info.checks.map((c) => (
            <div key={c.name} className="checkline">
              <span className={`chip ${c.ok ? "" : "accent"}`}>{c.ok ? "Ready" : "Missing"}</span>
              <div><strong>{c.name}</strong><p className="meta">{c.help}</p></div>
            </div>
          ))}
          <div className="card-actions">
            <button type="button" className="button primary" onClick={next}>Continue</button>
            <button type="button" className="button ghost" onClick={load}>Check again</button>
          </div>
        </div>
      ) : null}
      {step === 1 ? (
        <>
          <Import onDraft={setDraft} />
          <Builder key={draft ? "imported" : "saved"} initial={draft} saveLabel="Save and continue" onSaved={next} />
        </>
      ) : null}
      {step === 2 ? <Preferences initial={info.config} onSaved={next} /> : null}
      {step === 3 ? <TelegramStep connected={info.telegram} onDone={next} /> : null}
      {step === 4 ? (
        <div className="card panel">
          <p>You are set. The first scan takes a few minutes; matches appear on their own.</p>
          <div className="card-actions"><button type="button" className="button primary" onClick={scan}>Find my first offers</button></div>
        </div>
      ) : null}
    </div>
  );
}
