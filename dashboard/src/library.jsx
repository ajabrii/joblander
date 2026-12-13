// joblander's own OpenUI component library, styled after Nod (see ../NOTICE).
// Every string is rendered as plain text: much of it comes from job boards.
import { useEffect, useState } from "react";
import { createLibrary, defineComponent, useTriggerAction } from "@openuidev/react-lang";
import { z } from "zod";
import { Builder } from "./builder.jsx";
import { Wizard } from "./wizard.jsx";

const text = z.coerce.string();
const items = z.array(z.any());

const PATHS = {
  matches: "M4 13h4l2 3h4l2-3h4M4 13l2-8h12l2 8v6H4z",
  applied: "M4 12l16-8-6 16-3-6z",
  skipped: "M6 6l12 12M18 6L6 18",
  low: "M4 5h16l-6 7v6l-4 2v-8z",
  overview: "M5 20v-7M12 20V4M19 20v-11",
  panel: "M4 5h16v14H4zM9 5v14",
  setup: "M12 9a3 3 0 100 6 3 3 0 000-6zM12 3v3M12 18v3M3 12h3M18 12h3M6 6l2 2M16 16l2 2M18 6l-2 2M8 16l-2 2",
  builder: "M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5",
  pipeline: "M3 9h5v6H3zM16 3h5v6h-5zM16 15h5v6h-5zM8 12h4V6h4M12 12v6h4",
};

function Icon({ name }) {
  return (
    <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name] || PATHS.matches} />
    </svg>
  );
}

// joblander's mark: something coming down to land
function Mark() {
  return (
    <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
      <path d="M8 8l8 9 8-9" fill="none" stroke="currentColor" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" />
      <rect x="6" y="23" width="20" height="5" rx="2.5" fill="var(--primary)" />
    </svg>
  );
}

const App = defineComponent({
  name: "App",
  props: z.object({ pages: items, notice: z.any().optional(), setup: z.any().optional() }),
  description: "Shell with a side bar; shows one Page at a time.",
  component: function AppView({ props, renderNode }) {
    const pages = (props.pages || []).filter((p) => p?.props);
    const [active, setActive] = useState(() => location.hash.slice(1) || "matches");
    // a new install lands on Setup, and stays there while the wizard runs
    useEffect(() => {
      if (props.setup) setActive("setup");
    }, [props.setup]);
    // the side bar folds down to icons, and stays the way you left it
    const [folded, setFolded] = useState(() => localStorage.getItem("sidebar") === "folded");
    const fold = () => {
      localStorage.setItem("sidebar", folded ? "open" : "folded");
      setFolded(!folded);
    };
    const page = pages.find((p) => p.props.id === active) || pages[0];
    return (
      <div className={folded ? "shell folded" : "shell"}>
        <nav className="sidebar" aria-label="Sections">
          <div className="brand"><Mark /><span>joblander</span></div>
          {pages.map(({ props: p }) => (
            <button key={p.id} type="button" className="nav-item" aria-current={p.id === page?.props.id ? "page" : undefined}
              title={folded ? p.label : undefined}
              onClick={() => { setActive(p.id); history.replaceState(null, "", `#${p.id}`); }}>
              <Icon name={p.id} />
              <span>{p.label}</span>
              {p.count ? <em>{p.count}</em> : null}
            </button>
          ))}
          <button type="button" className="nav-item fold" aria-expanded={!folded}
            aria-label={folded ? "Expand side bar" : "Collapse side bar"} title={folded ? "Expand side bar" : undefined} onClick={fold}>
            <Icon name="panel" />
            <span>Collapse</span>
          </button>
        </nav>
        <main className="workspace">
          {renderNode(props.notice)}
          {page ? renderNode(page) : null}
        </main>
      </div>
    );
  },
});

const Page = defineComponent({
  name: "Page",
  props: z.object({ id: text, label: text, count: z.any().optional(), actions: items, children: items }),
  description: "One section: heading, actions and content.",
  component: ({ props, renderNode }) => (
    <section>
      <header className="page-heading">
        <h1>{props.label}</h1>
        <div className="actions">{renderNode(props.actions)}</div>
      </header>
      {renderNode(props.children)}
    </section>
  ),
});

const Button = defineComponent({
  name: "Button",
  props: z.object({ label: text, action: z.any(), variant: z.enum(["primary", "soft", "outline", "ghost"]).optional() }),
  description: "Pill button.",
  component: function ButtonView({ props }) {
    const trigger = useTriggerAction();
    return (
      <button type="button" className={`button ${props.variant || "outline"}`} onClick={() => trigger(props.label, undefined, props.action)}>
        {props.label}
      </button>
    );
  },
});

const Notice = defineComponent({
  name: "Notice",
  props: z.object({ message: text }),
  description: "Floating status message.",
  component: function NoticeView({ props }) {
    const message = String(props.message ?? "").trim();
    const [shown, setShown] = useState("");
    useEffect(() => {
      setShown(message);
      const timer = setTimeout(() => setShown(""), 6000);
      return () => clearTimeout(timer);
    }, [message]);
    return (
      <div className="notice-slot" role="status">
        {shown ? <div className="notice">{shown}</div> : null}
      </div>
    );
  },
});

const List = defineComponent({
  name: "List",
  props: z.object({ items, emptyTitle: text, emptyText: text }),
  description: "Stack of cards with an empty state.",
  component: ({ props, renderNode }) =>
    props.items?.length ? (
      <div className="list">{renderNode(props.items)}</div>
    ) : (
      <div className="empty">
        <h2>{props.emptyTitle}</h2>
        <p>{props.emptyText}</p>
      </div>
    ),
});

const Offer = defineComponent({
  name: "Offer",
  props: z.object({
    title: text, company: text, location: text, score: z.coerce.number(), reason: text,
    cv: text, actions: items, quiet: items.optional(), cover: z.any().optional(), warning: z.any().optional(),
  }),
  description: "Job offer card.",
  component: ({ props, renderNode }) => (
    <article className="card offer">
      <div className="ring" style={{ "--score": props.score }} title={`Scored ${props.score} out of 100`}>
        <span>{props.score}</span>
      </div>
      <div className="offer-body">
        <div className="card-head">
          <h2>{props.title}</h2>
          {props.cv === "ready" ? <span className="chip accent">CV ready</span> : null}
          {props.cv === "writing" ? <span className="chip info"><i className="spinner" />Writing CV</span> : null}
        </div>
        <p className="meta">{props.company}, {props.location}</p>
        <p className="reason">{props.reason}</p>
        {props.cover ? (
          <details className="cover">
            <summary>Cover letter</summary>
            {props.warning ? <p className="warning">Check these numbers, they are not in your profile: {props.warning}</p> : null}
            <p>{props.cover}</p>
            <button type="button" className="button outline" onClick={() => navigator.clipboard.writeText(props.cover)}>Copy letter</button>
          </details>
        ) : null}
        <div className="offer-actions">
          <div className="card-actions">{renderNode(props.actions)}</div>
          <div className="card-actions">{renderNode(props.quiet || [])}</div>
        </div>
      </div>
    </article>
  ),
});

const AutoBar = defineComponent({
  name: "AutoBar",
  props: z.object({ state: z.any(), on: z.any(), off: z.any() }),
  description: "Auto mode switch with what it is doing.",
  component: function AutoView({ props }) {
    const trigger = useTriggerAction();
    const state = props.state || {};
    return (
      <div className={`card auto${state.enabled ? " on" : ""}`}>
        <button type="button" role="switch" aria-checked={!!state.enabled} aria-label="Auto mode" className="switch"
          onClick={() => trigger("Auto mode", undefined, state.enabled ? props.off : props.on)}><i /></button>
        <div>
          <strong>Auto mode</strong>
          <p className="meta">{state.summary}</p>
        </div>
        {state.running ? <span className="chip info"><i className="spinner" />Working</span> : null}
      </div>
    );
  },
});

const CvBuilder = defineComponent({
  name: "CvBuilder",
  props: z.object({}),
  description: "Edit your CV and download it.",
  component: () => <Builder />,
});

const Row = defineComponent({
  name: "Row",
  props: z.object({ score: z.coerce.number(), title: text, company: text, reason: text }),
  description: "Compact line for a ruled-out offer.",
  component: ({ props }) => (
    <article className="card row">
      <span className="chip">{props.score}</span>
      <div>
        <h3>{props.title}</h3>
        <p className="meta">{props.company}. {props.reason}</p>
      </div>
    </article>
  ),
});

const Stats = defineComponent({
  name: "Stats",
  props: z.object({ tiles: items }),
  description: "Row of number tiles.",
  component: ({ props, renderNode }) => <div className="stats">{renderNode(props.tiles)}</div>,
});

const Stat = defineComponent({
  name: "Stat",
  props: z.object({ value: text, label: text }),
  description: "One number.",
  component: ({ props }) => (
    <div className="card stat">
      <strong>{props.value}</strong>
      <span>{props.label}</span>
    </div>
  ),
});

const ScoreChart = defineComponent({
  name: "ScoreChart",
  props: z.object({ title: text, labels: items, counts: items }),
  description: "Offers per score band, one series with a value on every bar.",
  component: ({ props }) => {
    const max = Math.max(1, ...(props.counts || []));
    return (
      <figure className="card chart">
        <figcaption>{props.title}</figcaption>
        <div className="bars">
          {(props.labels || []).map((label, i) => (
            <div key={label} className="bar" title={`${label}: ${props.counts[i]} offers`}>
              <div className="track">
                <b>{props.counts[i]}</b>
                <div style={{ height: `${(100 * props.counts[i]) / max}%` }} />
              </div>
              <span>{label}</span>
            </div>
          ))}
        </div>
      </figure>
    );
  },
});

// the agent drawn as a node canvas: boards feed a filter, Claude, then you
const NODE = { w: 168, h: 68 };

function wire(a, b) {
  const x1 = a.x + (a.w || NODE.w), y1 = a.y + (a.h || NODE.h) / 2;
  const x2 = b.x, y2 = b.y + (b.h || NODE.h) / 2;
  const bend = (x2 - x1) / 2;
  return `M${x1} ${y1}C${x1 + bend} ${y1} ${x2 - bend} ${y2} ${x2} ${y2}`;
}

const Pipeline = defineComponent({
  name: "Pipeline",
  props: z.object({ flow: z.any() }),
  description: "Node canvas of the agent with live counts.",
  component: ({ props }) => {
    const f = props.flow || {};
    const sources = (f.sources || []).map((s, i) => ({ x: 24, y: 24 + i * 52, w: 148, h: 40, ...s }));
    const height = Math.max(380, 48 + sources.length * 52);
    const mid = height / 2 - NODE.h / 2;
    const nodes = {
      filter: { x: 236, y: mid, title: "Keyword filter", note: `${f.passed ?? 0} of ${f.seen ?? 0} passed` },
      score: { x: 448, y: mid, title: "Claude scoring", note: `${f.scored ?? 0} scored, ${f.waiting ?? 0} waiting` },
      match: { x: 660, y: mid, title: "Matches", note: `${f.matches ?? 0} waiting for you`, hot: true },
      telegram: { x: 872, y: mid - 96, title: "Telegram alert", note: f.telegram ? "connected" : "not set up yet", off: !f.telegram },
      cv: { x: 872, y: mid + 96, title: "Tailored CV", note: `${f.cvs ?? 0} ready` },
      fill: { x: 1084, y: mid + 96, title: "Fill the form", note: "when you ask" },
      you: { x: 1084, y: mid - 8, title: "You press Submit", note: `${f.applied ?? 0} applied` },
    };
    const links = [["filter", "score"], ["score", "match"], ["match", "telegram"], ["match", "cv"], ["cv", "fill"]];
    const up = `M${nodes.fill.x + NODE.w / 2} ${nodes.fill.y}V${nodes.you.y + NODE.h}`;
    return (
      <div className="card canvas" tabIndex={0} aria-label="How an offer travels through joblander">
        <svg viewBox={`0 0 1276 ${height}`} role="img">
          <title>Job boards feed a keyword filter, Claude scoring and your matches, then a CV, the form and your Submit.</title>
          {sources.map((s) => <path key={s.name} className="wire" d={wire(s, nodes.filter)} />)}
          {links.map(([a, b]) => <path key={a + b} className={`wire${nodes[b].off ? " off" : ""}`} d={wire(nodes[a], nodes[b])} />)}
          <path className="wire" d={up} />
          {sources.map((s) => (
            <g key={s.name} className="node source" transform={`translate(${s.x} ${s.y})`}>
              <rect width={s.w} height={s.h} rx="20" />
              <text x="16" y="25">{s.name}</text>
              <text x={s.w - 16} y="25" textAnchor="end" className="sub">{s.count}</text>
            </g>
          ))}
          {Object.entries(nodes).map(([key, n]) => (
            <g key={key} className={`node${n.hot ? " hot" : ""}${n.off ? " off" : ""}`} transform={`translate(${n.x} ${n.y})`}>
              <rect width={NODE.w} height={NODE.h} rx="12" />
              <text x="16" y="29">{n.title}</text>
              <text x="16" y="50" className="sub">{n.note}</text>
            </g>
          ))}
        </svg>
      </div>
    );
  },
});

const SetupWizard = defineComponent({
  name: "Wizard",
  props: z.object({}),
  description: "First-run setup.",
  component: () => <Wizard />,
});

export const library = createLibrary({
  components: [App, Page, Button, Notice, List, Offer, Row, Stats, Stat, ScoreChart, Pipeline, AutoBar, CvBuilder, SetupWizard],
  root: "App",
});
