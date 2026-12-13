// CV builder: form on the left, the real page on the right.
import { useEffect, useRef, useState } from "react";

export async function post(path, body) {
  const res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const out = await res.json();
  if (!res.ok) throw new Error(out.error || `HTTP ${res.status}`);
  return out;
}

const lines = (value) => value.split("\n");
const commas = (value) => value.split(",");

function Field({ label, value, onChange, area, rows = 3, hint }) {
  const Tag = area ? "textarea" : "input";
  return (
    <label className="field">
      <span>{label}{hint ? <small> {hint}</small> : null}</span>
      <Tag value={value} rows={area ? rows : undefined} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

function Entries({ title, items, onChange, blank, name, children }) {
  const set = (i, patch) => onChange(items.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const move = (i, to) => {
    const next = [...items];
    next.splice(to, 0, ...next.splice(i, 1));
    onChange(next);
  };
  return (
    <fieldset>
      <legend>{title}</legend>
      {items.map((item, i) => (
        <details key={item.key} className="entry">
          <summary>{name(item) || "New entry"}</summary>
          {children(item, (patch) => set(i, patch))}
          <div className="card-actions">
            <button type="button" className="button ghost" disabled={i === 0} onClick={() => move(i, i - 1)}>Move up</button>
            <button type="button" className="button ghost" disabled={i === items.length - 1} onClick={() => move(i, i + 1)}>Move down</button>
            <button type="button" className="button ghost" onClick={() => onChange(items.filter((_, j) => j !== i))}>Remove</button>
          </div>
        </details>
      ))}
      <button type="button" className="button outline" onClick={() => onChange([...items, { ...blank, key: crypto.randomUUID() }])}>
        Add {title.toLowerCase().replace(/s$/, "")}
      </button>
    </fieldset>
  );
}

// textareas keep the text as typed; lists are made only when sending
const toDraft = (p) => ({
  ...p,
  links: (p.links || []).join("\n"),
  headlines: (p.headlines || []).join("\n"),
  skills: (p.skills || []).join(", "),
  experience: (p.experience || []).map((x) => ({ ...x, key: crypto.randomUUID() })),
  projects: (p.projects || []).map((x) => ({ ...x, bullets: (x.bullets || []).join("\n"), show: x.show !== false, key: crypto.randomUUID() })),
});
const toProfile = (d) => ({
  ...d,
  links: lines(d.links),
  headlines: lines(d.headlines),
  skills: commas(d.skills),
  experience: d.experience.map(({ key, ...x }) => x),
  projects: d.projects.map(({ key, bullets, ...x }) => ({ ...x, bullets: lines(bullets) })),
});

export function Builder({ initial, saveLabel = "Save", onSaved }) {
  const [draft, setDraft] = useState(() => (initial ? toDraft(initial) : null));
  const [html, setHtml] = useState("");
  const [status, setStatus] = useState("");
  const [dirty, setDirty] = useState(Boolean(initial));
  const [busy, setBusy] = useState(false);
  const [scale, setScale] = useState(0.6);
  const frame = useRef(null);
  const loaded = draft !== null;

  useEffect(() => {
    if (initial) return;
    fetch("/api/profile").then((r) => r.json()).then((p) => setDraft(toDraft(p))).catch((e) => setStatus(e.message));
  }, []);

  useEffect(() => {
    if (!draft) return;
    const timer = setTimeout(() => {
      post("/api/preview", { profile: toProfile(draft) })
        .then((r) => { setHtml(r.html); setStatus((s) => (s.startsWith("Preview") ? "" : s)); })
        .catch((e) => setStatus(`Preview: ${e.message}`));
    }, 350);
    return () => clearTimeout(timer);
  }, [draft]);

  useEffect(() => {
    if (!frame.current) return;
    const watch = new ResizeObserver(([entry]) => setScale(entry.contentRect.width / 794));
    watch.observe(frame.current);
    return () => watch.disconnect();
  }, [loaded]);

  if (!draft) return <p className="meta">{status || "Loading your profile..."}</p>;

  const set = (key) => (value) => { setDraft((d) => ({ ...d, [key]: value })); setDirty(true); setStatus(""); };
  const run = async (work) => {
    setBusy(true);
    try { setStatus(await work()); } catch (e) { setStatus(e.message); }
    setBusy(false);
  };
  const save = async () => {
    await post("/api/profile", { profile: toProfile(draft) });
    setDirty(false);
    return "Saved. New tailored CVs use these facts.";
  };
  const download = () => run(async () => {
    await save();
    const { pages } = await post("/api/export", {});
    const link = document.createElement("a");
    link.href = "/api/general.pdf";
    link.download = `${draft.name.replace(/\W+/g, "_")}_CV.pdf`;
    link.click();
    return pages > 1 ? `Downloaded, but it runs to ${pages} pages. Untick a project or shorten some text.` : "Downloaded, one page.";
  });

  return (
    <div className="builder">
      <div className="builder-form">
        <fieldset>
          <legend>About you</legend>
          <div className="pair">
            <Field label="Name" value={draft.name} onChange={set("name")} />
            <Field label="Location" value={draft.location} onChange={set("location")} />
            <Field label="Email" value={draft.email} onChange={set("email")} />
            <Field label="Phone" value={draft.phone} onChange={set("phone")} />
          </div>
          <Field label="Links" hint="one per line" area rows={2} value={draft.links} onChange={set("links")} />
          <Field label="Website" hint="used to fill forms" value={draft.website || ""} onChange={set("website")} />
          <Field label="Headlines" hint="one per line, the first is on this CV" area value={draft.headlines} onChange={set("headlines")} />
          <Field label="Summary" area rows={4} value={draft.summary} onChange={set("summary")} />
          <Field label="Skills" hint="separated by commas" area value={draft.skills} onChange={set("skills")} />
          <Field label="Languages" value={draft.languages} onChange={set("languages")} />
        </fieldset>
        <Entries title="Projects" items={draft.projects} onChange={set("projects")} name={(x) => x.name}
          blank={{ name: "", stack: "", bullets: "", show: true }}>
          {(x, patch) => (
            <>
              <label className="check"><input type="checkbox" checked={x.show} onChange={(e) => patch({ show: e.target.checked })} /> Show on this CV</label>
              <div className="pair">
                <Field label="Name" value={x.name} onChange={(name) => patch({ name })} />
                <Field label="Built with" value={x.stack} onChange={(stack) => patch({ stack })} />
              </div>
              <Field label="What it does" hint="one point per line" area value={x.bullets} onChange={(bullets) => patch({ bullets })} />
            </>
          )}
        </Entries>
        <Entries title="Experience" items={draft.experience} onChange={set("experience")} name={(x) => [x.role, x.org].filter(Boolean).join(", ")}
          blank={{ role: "", org: "", when: "", what: "" }}>
          {(x, patch) => (
            <>
              <div className="pair">
                <Field label="Role" value={x.role} onChange={(role) => patch({ role })} />
                <Field label="Where" value={x.org} onChange={(org) => patch({ org })} />
              </div>
              <Field label="When" value={x.when} onChange={(when) => patch({ when })} />
              <Field label="What you did" area value={x.what} onChange={(what) => patch({ what })} />
            </>
          )}
        </Entries>
      </div>
      <div className="builder-preview">
        <div className="builder-bar">
          <span className="meta" role="status">{status || (dirty ? "Unsaved changes" : "All saved")}</span>
          <div className="card-actions">
            <button type="button" className="button outline" disabled={busy || (!dirty && !onSaved)}
              onClick={() => run(async () => { const done = await save(); onSaved?.(); return done; })}>{saveLabel}</button>
            <button type="button" className="button primary" disabled={busy} onClick={download}>Download PDF</button>
          </div>
        </div>
        <div className="paper" ref={frame}>
          <iframe title="CV preview" sandbox="" srcDoc={html} style={{ transform: `scale(${scale})` }} />
        </div>
      </div>
    </div>
  );
}
