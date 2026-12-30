import React, { useEffect, useState, useRef, Component } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  PanelLeft,
  Plus,
  Search,
  ArrowUp,
  Square,
  Paperclip,
  Link2,
  Copy,
  Check,
  Trash2,
  Pencil,
  BookOpen,
  Globe2,
  ChartNoAxesColumn,
  CornerDownRight,
  X,
  Feather,
  ArrowRight,
  FileText,
} from "lucide-react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  ScatterChart,
  Scatter,
  PieChart,
  Pie,
  Legend,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
} from "recharts";
import "./ai7.css";

const uuid = () => crypto.randomUUID();
async function api(path, method = "GET", payload, signal, download = false) {
  const form = payload instanceof FormData;
  const res = await fetch(
    path.startsWith("/api/") ? path : "/api/ai-7" + path,
    {
      method,
      cache: "no-store",
      signal,
      headers: {
        Authorization:
          "Bearer " + (localStorage.getItem("bawaslu_access_token") || ""),
        ...(!form && payload ? { "Content-Type": "application/json" } : {}),
      },
      body: form ? payload : JSON.stringify(payload),
    },
  );
  if (download && res.ok) return res.blob();
  const data = await res.json().catch(() => ({}));
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Request failed (" + res.status + "). Check your entries.",
    );
  return data;
}
const href = (s) => (/^https:\/\//i.test(s.url || "") ? s.url : undefined);
function Cite({ source: s, number }) {
  if (!s) return null;
  const label = [s.title, s.locator, s.published_at]
    .filter(Boolean)
    .join(" · ");
  const text = number ? "[" + number + "]" : label;
  return href(s) ? (
    <a
      className="a7cite"
      target="_blank"
      rel="noopener noreferrer"
      title={label}
      aria-label={number ? number + ". " + label : label}
      href={href(s)}
    >
      {text} ↗
    </a>
  ) : (
    <span className="a7cite" title={label}>
      {text}
    </span>
  );
}
class PlotGuard extends Component {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <small role="status">Chart unavailable. See the data below.</small>
    ) : (
      this.props.children
    );
  }
}
function displayValue(point) {
  const number = point.value.toLocaleString(undefined, {
    maximumSignificantDigits: 17,
  });
  return [point.bound, number].filter(Boolean).join(" ");
}
// Join only exact observations with matching labels from the same source.
// Unmatched groups keep their own axes and their original export datasets.
function alignSeries(turn) {
  const [left, right] = turn.series;
  if (
    !right ||
    turn.series.length !== 2 ||
    left.period !== right.period ||
    left.kind !== right.kind ||
    left.points.length < 2 ||
    left.points.length !== right.points.length ||
    [...left.points, ...right.points].some(
      (p) => p.bound || p.source !== left.points[0].source,
    )
  )
    return null;
  const pairs = left.points.map((p) => ({
    label: p.label,
    x: p.value,
    y: right.points.find((r) => r.label === p.label)?.value,
  }));
  if (pairs.some((p) => !Number.isFinite(p.y))) return null;
  if (
    left.metric === right.metric &&
    left.unit === right.unit &&
    left.population !== right.population &&
    /compare|grouped|side.by.side|banding/i.test(turn.question)
  ) {
    return {
      pairs,
      names: [left.population, right.population],
      title: [left.metric, left.unit, left.period].join(" · "),
    };
  }
  if (
    left.metric !== right.metric &&
    left.population === right.population &&
    pairs.length >= 3 &&
    /scatter|relationship|correlat|korelasi|hubungan|sebar/i.test(turn.question)
  ) {
    return {
      pairs,
      names: turn.series.map((s) => s.metric + " (" + s.unit + ")"),
      title: [left.population, left.period].join(" · "),
      scatter: true,
    };
  }
  return null;
}

function Visuals({ turn, sources }) {
  const aligned = alignSeries(turn);
  if (!aligned)
    return turn.series.map((g, i) => (
      <Visual
        key={i}
        series={g}
        sources={sources}
        stacked={
          g.partition && /stacked|bertumpuk|bertindan/i.test(turn.question)
        }
      />
    ));
  const { pairs, names, title, scatter } = aligned;
  return (
    <figure>
      <figcaption>{title}</figcaption>
      <PlotGuard>
        <ResponsiveContainer width="100%" height={260}>
          {scatter ? (
            <ScatterChart margin={{ bottom: 24, left: 12, right: 24, top: 12 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis
                type="number"
                dataKey="x"
                name={names[0]}
                label={{ value: names[0], position: "bottom" }}
              />
              <YAxis
                type="number"
                dataKey="y"
                name={names[1]}
                label={{ value: names[1], angle: -90, position: "insideLeft" }}
              />
              <Tooltip />
              <Scatter data={pairs} fill="#14766f" isAnimationActive={false} />
            </ScatterChart>
          ) : (
            <BarChart data={pairs}>
              <CartesianGrid vertical={false} stroke="#dfe8e7" />
              <XAxis dataKey="label" />
              <YAxis />
              <Legend />
              <Tooltip />
              <Bar
                name={names[0]}
                dataKey="x"
                fill="#14766f"
                isAnimationActive={false}
              />
              <Bar
                name={names[1]}
                dataKey="y"
                fill="#b65d36"
                isAnimationActive={false}
              />
            </BarChart>
          )}
        </ResponsiveContainer>
      </PlotGuard>
      <details>
        <summary>Data &amp; sources</summary>
        <div className="a7table">
          <table>
            <thead>
              <tr>
                <th>Label</th>
                <th>{names[0]}</th>
                <th>{names[1]}</th>
              </tr>
            </thead>
            <tbody>
              {pairs.map((row) => (
                <tr key={row.label}>
                  <th>{row.label}</th>
                  <td>{row.x}</td>
                  <td>{row.y}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Cite source={sources[turn.series[0].points[0].source]} />
      </details>
    </figure>
  );
}
function Visual({ series: g, sources, stacked }) {
  const line = g.kind === "line",
    Chart = line ? LineChart : BarChart;
  const label = [g.metric, g.unit, g.population, g.period].join(" · ");
  return (
    <figure>
      <figcaption>{label}</figcaption>
      {g.points.length === 1 ? (
        <p className="a7figure">
          {displayValue(g.points[0])} <small>{g.points[0].label}</small>
        </p>
      ) : (
        <PlotGuard>
          <div
            role="img"
            aria-label={g.points
              .map((p) => p.label + " " + displayValue(p))
              .join(", ")}
          >
            <ResponsiveContainer width="100%" height={226}>
              {stacked ? (
                <BarChart
                  data={[
                    {
                      label: g.population,
                      first: g.points[0].value,
                      second: g.points[1].value,
                    },
                  ]}
                >
                  <XAxis dataKey="label" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar
                    dataKey="first"
                    name={g.points[0].label}
                    stackId="total"
                    fill="#14766f"
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="second"
                    name={g.points[1].label}
                    stackId="total"
                    fill="#b65d36"
                    isAnimationActive={false}
                  />
                </BarChart>
              ) : g.kind === "donut" ? (
                <PieChart>
                  <Pie
                    data={g.points.map((p, i) => ({
                      ...p,
                      fill: ["#14766f", "#b65d36"][i % 2],
                    }))}
                    dataKey="value"
                    nameKey="label"
                    innerRadius="48%"
                    outerRadius="76%"
                    isAnimationActive={false}
                  />
                  <Legend
                    formatter={(name, entry) =>
                      name + " · " + displayValue(entry.payload)
                    }
                  />
                  <Tooltip />
                </PieChart>
              ) : (
                <Chart
                  data={g.points}
                  margin={{ right: 22, top: 15, bottom: 8, left: 0 }}
                >
                  <CartesianGrid vertical={false} stroke="#dfe8e7" />
                  <XAxis
                    dataKey="label"
                    tick={{ fontSize: 11 }}
                    minTickGap={16}
                  />
                  <YAxis width={46} tick={{ fontSize: 11 }} />
                  <Tooltip
                    formatter={(value, name, item) => [
                      displayValue(item.payload ?? { value }),
                      name,
                    ]}
                  />
                  {line ? (
                    <Line
                      dataKey="value"
                      name={g.metric}
                      stroke="#14766f"
                      strokeWidth={3}
                      dot={{ r: 4 }}
                      isAnimationActive={false}
                    />
                  ) : (
                    <Bar
                      name={g.metric}
                      dataKey="value"
                      fill="#14766f"
                      radius={[4, 4, 0, 0]}
                      isAnimationActive={false}
                    />
                  )}
                </Chart>
              )}
            </ResponsiveContainer>
          </div>
        </PlotGuard>
      )}
      <details>
        <summary>Data & sources</summary>
        <table className="a7data">
          <tbody>
            {g.points.map((p) => (
              <tr key={p.label}>
                <th>{p.label}</th>
                <td>{displayValue(p)}</td>
                <td>
                  <Cite source={sources[p.source]} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
async function downloadFile(t, kind, appendix) {
  const blob = await api(
    "/history/" +
      t.chat_id +
      "/" +
      t.id +
      "/export/" +
      kind +
      "?trail=" +
      appendix,
    "GET",
    undefined,
    undefined,
    true,
  );
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "AI-7-" + t.id.slice(0, 8) + "." + kind;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
function Answer({
  turn: t,
  action,
  select,
  busy,
  notify,
  retry,
  appendix,
  setAppendix,
  guide,
}) {
  const [copied, setCopied] = useState(false);
  const [visible, setVisible] = useState(t.show_visual);
  if (t.unavailable)
    return <p>Source access changed. This answer is unavailable.</p>;
  const sources = Object.fromEntries(t.sources.map((s) => [s.id, s]));
  const references = [];
  const numbers = new Map();
  const refNumbers = t.blocks.map(({ refs }) => {
    const indices = new Set();
    for (const id of refs) {
      const s = sources[id];
      if (!s) continue;
      const key = JSON.stringify([href(s) || id, s.locator || ""]);
      if (!numbers.has(key)) numbers.set(key, references.push(s));
      indices.add(numbers.get(key));
    }
    return [...indices];
  });
  const cited = new Set(t.blocks.flatMap((b) => b.refs));
  const trailSources = [
    ...references,
    ...t.sources.filter((s) => !cited.has(s.id)),
  ];
  async function copy() {
    try {
      if (!t.unsaved && (t.source !== "web" || t.attachments?.length))
        await api("/history/" + t.chat_id + "/" + t.id + "/access");
      const plain = [
        ...t.blocks.map((b, i) =>
          [b.text, refNumbers[i].map((n) => "[" + n + "]").join(" ")]
            .filter(Boolean)
            .join("\n"),
        ),
        references
          .map((s, i) =>
            ["[" + (i + 1) + "]", s.title, s.locator, href(s)]
              .filter(Boolean)
              .join(" "),
          )
          .join("\n"),
      ]
        .filter(Boolean)
        .join("\n\n");
      await navigator.clipboard.writeText(
        plain +
          t.series
            .map(
              (g) =>
                "\n\n" +
                [g.metric, g.unit, g.period, g.population].join(" · ") +
                "\n" +
                g.points
                  .map(
                    (p) =>
                      p.label +
                      " — " +
                      p.value +
                      " [" +
                      sources[p.source].title +
                      "]",
                  )
                  .join("\n"),
            )
            .join(""),
      );
      setCopied(true);
      setTimeout(() => setCopied(false), 1700);
    } catch {
      notify("Copy failed. Select the text to copy it manually.");
    }
  }
  async function download(kind) {
    try {
      await downloadFile(t, kind, appendix);
    } catch (e) {
      notify(e.message);
    }
  }
  return (
    <article id={"turn-" + t.id}>
      <div className="a7q">{t.question}</div>
      <header>
        <span className="a7sig">7</span>
        <b>AI-7</b>
        <small>
          {t.coverage === "partial"
            ? "Partial coverage"
            : t.trace?.premises_only
              ? "From supplied information"
              : t.verification === "reviewed"
                ? "Sources reviewed"
                : "Conversation"}{" "}
          · {t.language}
        </small>
      </header>
      <div className="a7body">
        {t.blocks.map((b, i) => (
          <div key={i}>
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                input: ({ checked }) => <input type="checkbox" checked={Boolean(checked)} disabled readOnly aria-label="Draft checklist item" />,
                table: ({ children }) => (
                  <div
                    className="a7table"
                    tabIndex={0}
                    role="region"
                    aria-label="Data table"
                  >
                    <table>{children}</table>
                  </div>
                ),
              }}
              skipHtml
              disallowedElements={["img", "a"]}
              unwrapDisallowed
            >
              {b.text}
            </ReactMarkdown>
            {refNumbers[i].map((n) => (
              <Cite key={n} source={references[n - 1]} number={n} />
            ))}
          </div>
        ))}
      </div>
      {t.visual_selection === "requested_comparison_unavailable" && (
        <small role="status">{
          ({English: "The requested comparison could not be verified from the available figures.", Indonesian: "Perbandingan yang diminta belum dapat diverifikasi dari angka yang tersedia.", Malay: "Perbandingan yang diminta tidak dapat disahkan daripada angka yang tersedia."})[t.language] || "The requested comparison could not be verified from the available figures."
        }</small>
      )}
      {t.visual_error && (
        <small role="status">
          The chart could not be displayed. The answer is still available.
        </small>
      )}
      {visible && (
        <PlotGuard>
          <Visuals turn={t} sources={sources} />
        </PlotGuard>
      )}
      {t.trace?.public_skipped && (
        <small>
          No public query was sent. Use the separate public search field to add
          web results.
        </small>
      )}
      {(t.sources.length > 0 || t.trail.length > 0) && (
        <details className="a7trail">
          <summary>Research Trail · {trailSources.length} sources</summary>
          {t.trail.map((s, i) => (
            <section key={i}>
              <b>{s.query}</b> {s.failure}
              {s.pages.map((p) => (
                <p key={p.url}>
                  {p.status} · {p.url}
                </p>
              ))}
            </section>
          ))}
          {trailSources.map((s, i) => (
            <section key={s.id}>
              <small>
                {i < references.length ? "[" + (i + 1) + "] " : ""}
                {s.group} · {s.id}
              </small>{" "}
              <Cite source={s} />
              <p>{s.excerpt}</p>
            </section>
          ))}
          <label>
            <input
              type="checkbox"
              checked={appendix}
              onChange={(e) => setAppendix(e.target.checked)}
            />{" "}
            Include trail in exports
          </label>
        </details>
      )}
      <div className="a7tools">
        <button onClick={copy}>
          {copied ? <Check /> : <Copy />}
          {copied ? "Copied" : "Copy"}
        </button>
        {t.series.length > 0 && (
          <button onClick={() => setVisible(!visible)}>
            {visible ? "Hide chart" : "Show chart"}
          </button>
        )}
        {!t.unsaved && (
          <>
            <button disabled={busy} onClick={() => select(t)}>
              <CornerDownRight />
              Reply
            </button>
            <button disabled={busy} onClick={() => guide(t, false)}>Next steps</button>
            <button disabled={busy} onClick={() => guide(t, true)}>Draft checklist</button>
            <select
              aria-label="Revise answer"
              value=""
              disabled={busy}
              onChange={(e) => action(t, e.target.value)}
            >
              <option value="" disabled>
                Revise
              </option>
              <option value="summarize">Summarize</option>
              <option value="simplify">Simplify</option>
              {["English", "Indonesian", "Malay"].map((l) => (
                <option key={l} value={l}>
                  Translate · {l}
                </option>
              ))}
            </select>
            {["pdf", "docx", "xlsx"].map((k) => (
              <button key={k} onClick={() => download(k)}>
                {k.toUpperCase()}
              </button>
            ))}
            {t.reference && (
              <button onClick={() => select(null, t.reference)}>
                Original
              </button>
            )}
          </>
        )}
      </div>
      {t.unsaved && (
        <div className="a7warn">
          {t.unsaved === "full" ? "History full. " : ""}Not saved. Copy before
          leaving. <button onClick={() => retry(t)}>Retry save</button>
        </div>
      )}
    </article>
  );
}
const stages = {
  preparing: "Preparing your question",
  reading: "Reading public sources",
  writing: "Writing and checking the answer",
  finalizing: "Saving your answer",
};
const prompts = [
  [
    Globe2,
    "Compare evidence",
    "Compare documented effects of coastal storms across neighboring regions. What explains the different responses?",
  ],
  [
    ChartNoAxesColumn,
    "Explore a trend",
    "Show annual voter turnout in Indonesia over the last three presidential elections. Explain how each figure was measured.",
  ],
  [
    Feather,
    "Draft a briefing",
    "Draft a one-page briefing for field officers on verifying public claims.",
  ],
];
export default function AI7Assistant() {
  const [settings, setSettings] = useState({}),
    [mode, setMode] = useState("research"),
    [source, setSource] = useState("web"),
    [versions, setVersions] = useState([]),
    [library, setLibrary] = useState([]),
    [publicQ, setPublicQ] = useState("");
  const [cid, setCid] = useState(uuid),
    [turns, setTurns] = useState([]),
    [saved, setSaved] = useState([]),
    [files, setFiles] = useState([]),
    [q, setQ] = useState(""),
    [search, setSearch] = useState(""),
    [reference, setRef] = useState(null);
  const [panel, setPanel] = useState(() => window.innerWidth >= 1100),
    [error, notify] = useState(""),
    [stage, setStage] = useState(""),
    [pending, setPending] = useState(""),
    [appendix, setAppendix] = useState(false),
    [more, setMore] = useState(false),
    [older, setOlder] = useState(false),
    [output, setOutput] = useState("");
  const text = useRef(),
    list = useRef(),
    controller = useRef(),
    upload = useRef(),
    lock = useRef(false);
  const busy = !!stage,
    docs = source.startsWith("documents"),
    dirty = turns.some((t) => t.unsaved);
  const guard = () =>
    !(q.trim() || dirty || busy) ||
    window.confirm("Leave this chat? Unsaved text may be lost.");
  function report(e) {
    if (e.name !== "AbortError") notify(e.message);
  }
  async function refresh(offset = 0) {
    try {
      const data = await api("/history?offset=" + offset);
      setSaved((old) => (offset ? [...old, ...data] : data));
      setMore(data.length === 25);
    } catch (e) {
      report(e);
    }
  }
  useEffect(() => {
    api("/readiness").then(setSettings).catch(report);
    refresh();
    return () => controller.current?.abort();
  }, []);
  useEffect(() => {
    function warn(e) {
      if (dirty || busy || q.trim()) {
        e.preventDefault();
        e.returnValue = "";
      }
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty, busy, q]);
  useEffect(() => {
    if (docs)
      api("/api/dania-knowledge/documents")
        .then((r) =>
          setLibrary(
            r.documents.filter(
              (d) => d.review_status === "APPROVED" && d.can_ask_dania,
            ),
          ),
        )
        .catch(report);
  }, [docs]);
  function bottom() {
    requestAnimationFrame(() => {
      if (list.current) list.current.scrollTop = list.current.scrollHeight;
    });
  }
  async function open(id, offset = 0, force = false) {
    if (busy || (!offset && !force && !guard())) return;
    setStage("Opening…");
    notify("");
    try {
      const r = id
        ? await api("/history/" + id + "?offset=" + offset)
        : { turns: [], files: [] };
      setOlder(r.turns.length === 10);
      if (offset) {
        setTurns((ts) => [...r.turns, ...ts]);
        return;
      }
      const last = r.turns.at(-1);
      setCid(id || uuid());
      setQ("");
      setFiles(r.files);
      setTurns(r.turns);
      setRef(null);
      setMode(last?.mode || "research");
      setSource(last?.source || "web");
      setVersions(last?.versions || []);
      setPublicQ("");
      setOutput("");
      if (innerWidth < 1100) setPanel(false);
      bottom();
    } catch (e) {
      report(e);
    } finally {
      setStage("");
    }
  }
  async function manage(row, del) {
    try {
      const path = "/history/" + row.chat_id;
      if (del) {
        if (!confirm("Delete this chat and its files?")) return;
        await api(path, "DELETE");
        if (row.chat_id === cid) open(null, 0, true);
      } else {
        const title = prompt("Chat title", row.title);
        if (!title?.trim()) return;
        await api(path, "PATCH", { title });
      }
      refresh();
    } catch (e) {
      report(e);
    }
  }
  function select(t, id) {
    if (id) {
      const original = turns.find((x) => x.id === id);
      if (!original) {
        notify("Load earlier turns to return to this answer.");
        return;
      }
      document.getElementById("turn-" + id)?.scrollIntoView({ block: "start" });
      t = original;
    }
    if (t) {
      setSource(t.source);
      setVersions(t.versions);
      setPublicQ("");
    }
    setRef(t);
    text.current?.focus({ preventScroll: true });
  }
  function draft(value) {
    if (q.trim() && !confirm("Replace the current draft?")) return false;
    setQ(value);
    text.current?.focus();
  }
  async function submit(t = null, kind = "ask") {
    const translate = ["English", "Indonesian", "Malay"].includes(kind);
    const question = t
      ? translate
        ? "Translate into " + kind
        : kind + " this answer"
      : q.trim();
    if (lock.current || busy || !question) return;
    const format = question.match(/\b(pdf|word|docx|excel|xlsx)\b/i);
    if (
      !t &&
      format &&
      /^(export|download|save|give me the underlying data|unduh|ekspor)\b/i.test(
        question,
      )
    ) {
      const available = turns.filter((x) => !x.unavailable && !x.unsaved);
      const formats = Array.from(
        question.matchAll(/\b(pdf|word|docx|excel|xlsx)\b/gi),
      );
      const downloads = [];
      let start = 0;
      let target = reference || available.at(-1);
      for (const match of formats) {
        const clause = question.slice(start, match.index);
        start = match.index + match[0].length;
        if (/\b(latest|last|newest|terakhir|terbaru)\b/i.test(clause)) {
          target = available.at(-1);
        } else if (
          /\b(earlier|previous|original|first|sebelumnya)\b/i.test(clause)
        ) {
          const latest = available.at(-1);
          const parent = available.find((x) => x.id === latest?.reference);
          target =
            reference ||
            (/\bfirst\b/i.test(clause)
              ? !older && available[0]
              : parent || (available.length === 2 && !older && available[0]));
        }
        if (!target) {
          notify("Choose a saved version with Reply or its export buttons.");
          return;
        }
        const token = match[1].toLowerCase();
        const format = { word: "docx", excel: "xlsx" }[token] || token;
        if (
          !downloads.some(
            (x) => x.target.id === target.id && x.format === format,
          )
        )
          downloads.push({ target, format });
      }
      lock.current = true;
      setStage("Preparing downloads");
      try {
        for (const file of downloads)
          await downloadFile(file.target, file.format, appendix);
        setQ("");
      } catch (e) {
        report(e);
      } finally {
        lock.current = false;
        setStage("");
      }
      return;
    }
    const origin = t || reference;
    const body = {
      id: uuid(),
      chat_id: cid,
      question,
      mode,
      source: origin?.source || source,
      reference: origin?.id || null,
      versions: origin?.versions || versions,
      public_query: t ? "" : publicQ,
      action: translate ? "translate" : kind,
      output: translate ? kind : output,
    };
    lock.current = true;
    notify("");
    setStage(stages.preparing);
    setPending(question);
    if (!t) setQ("");
    bottom();
    const ctrl = new AbortController();
    controller.current = ctrl;
    const timer = setInterval(async () => {
      try {
        const r = await api("/progress/" + cid);
        if (controller.current === ctrl && stages[r.stage])
          setStage(stages[r.stage]);
      } catch {}
    }, 1300);
    try {
      const r = await api("/chat", "POST", body, ctrl.signal);
      setTurns((old) => [
        ...old,
        { ...r.turn, unsaved: r.saved ? false : r.reason || true },
      ]);
      setRef(null);
      setPublicQ("");
      if (r.saved) refresh();
    } catch (e) {
      if (!t) setQ(question);
      report(e);
    } finally {
      clearInterval(timer);
      controller.current = null;
      lock.current = false;
      setStage("");
      setPending("");
      bottom();
    }
  }
  async function retry(t) {
    try {
      const r = await api("/history/" + cid + "/" + t.id + "/retry", "POST");
      if (!r.saved) throw Error("Could not save. Copy before leaving.");
      setTurns((old) => old.map((x) => (x.id === t.id ? r.turn : x)));
      refresh();
    } catch (e) {
      report(e);
    }
  }
  async function attach(f) {
    const url = f ? "" : prompt("Public HTTPS link");
    if (!f && !url) return;
    setStage("Reading attachment…");
    notify("");
    try {
      const data = new FormData();
      if (f) data.append("file", f);
      const item = await api(
        (f ? "/files/" : "/links/") + cid,
        "POST",
        f ? data : { url, source },
      );
      setFiles((prev) => [...prev, item]);
    } catch (e) {
      report(e);
    } finally {
      setStage("");
    }
  }
  async function detach(id) {
    try {
      await api("/files/" + cid + "/" + id, "DELETE");
      setFiles((old) => old.filter((f) => f.id !== id));
      setRef(null);
      setTurns((old) =>
        old.map((t) =>
          t.attachments?.includes(id) ? { id: t.id, unavailable: true } : t,
        ),
      );
    } catch (e) {
      report(e);
    }
  }
  return (
    <div className="ai7">
      <header className="a7top">
        <button
          aria-label="Chat history"
          aria-expanded={panel}
          onClick={() => setPanel(!panel)}
        >
          <PanelLeft />
        </button>
        <b>AI-7</b>
        <span className="a7divider" />
        <span>Research assistant</span>
        <button className="a7new" disabled={busy} onClick={() => open(null)}>
          <Plus /> New chat
        </button>
      </header>
      <div className="a7shell">
        {panel && (
          <aside>
            <label>
              <Search />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search chats"
              />
            </label>
            <small>CHAT HISTORY</small>
            {saved.length === 0 && <p>Your conversations will appear here.</p>}
            {saved
              .filter((row) =>
                row.title.toLowerCase().includes(search.toLowerCase()),
              )
              .map((row) => (
                <div
                  key={row.chat_id}
                  className={cid === row.chat_id ? "active" : ""}
                >
                  <button
                    disabled={busy}
                    onClick={() => open(row.chat_id)}
                    title={row.title}
                  >
                    {row.title}
                  </button>
                  <button
                    disabled={busy}
                    aria-label="Rename"
                    onClick={() => manage(row, false)}
                  >
                    <Pencil />
                  </button>
                  <button
                    disabled={busy}
                    aria-label="Delete"
                    onClick={() => manage(row, true)}
                  >
                    <Trash2 />
                  </button>
                </div>
              ))}
            {more && (
              <button onClick={() => refresh(saved.length)}>Load more</button>
            )}
          </aside>
        )}
        <section className="a7main">
          <div ref={list} className="a7scroll">
            {older && (
              <button disabled={busy} onClick={() => open(cid, turns.length)}>
                Earlier messages
              </button>
            )}
            {!turns.length && !pending && (
              <div className="a7welcome">
                <div className="a7emblem">
                  <BookOpen />
                </div>
                <h1>What would you like to explore?</h1>
                <p>
                  Ask a question, bring a document, or turn your findings into a
                  draft.
                </p>
                <div className="a7prompts">
                  {prompts.map(([Icon, title, value]) => (
                    <button key={title} onClick={() => draft(value)}>
                      <Icon />
                      <span>{title}</span>
                      <ArrowRight />
                    </button>
                  ))}
                </div>
              </div>
            )}
            {turns.map((t) => (
              <Answer
                key={t.id}
                turn={t}
                action={submit}
                select={select}
                guide={(turn, checklist) => {
                  const questions = {
                    English: checklist ? "Draft a practical checklist for officer review based on these findings. Include suggested roles, prerequisites and completion evidence. Identify any legal authority or deadlines that need verification." : "Based on these findings, what should Bawaslu officers do next? Explain the evidence for each proposed action, who could handle it, what must be verified first and how to check completion.",
                    Indonesian: checklist ? "Buat draf daftar periksa untuk ditinjau petugas berdasarkan temuan ini. Sertakan peran yang disarankan, prasyarat, bukti penyelesaian, dan dasar hukum atau tenggat yang perlu diverifikasi." : "Berdasarkan temuan ini, apa tindak lanjut yang disarankan bagi petugas Bawaslu? Jelaskan bukti pendukung, peran petugas, verifikasi awal, dan bukti penyelesaian.",
                    Malay: checklist ? "Sediakan draf senarai semak untuk semakan pegawai berdasarkan dapatan ini. Sertakan peranan, prasyarat, bukti penyelesaian serta kuasa atau tempoh yang perlu disahkan. Sila jawab dalam Bahasa Melayu." : "Berdasarkan dapatan ini, apakah cadangan tindakan seterusnya bagi pegawai Bawaslu? Jelaskan bukti, peranan, prasyarat dan bukti penyelesaian. Sila jawab dalam Bahasa Melayu."
                  };
                  if (draft(questions[turn.language] || questions.English) !== false) select(turn);
                }}
                busy={busy}
                notify={notify}
                retry={retry}
                appendix={appendix}
                setAppendix={setAppendix}
              />
            ))}
            {pending && <div className="a7q">{pending}</div>}
            {!busy &&
              turns.at(-1)?.suggestions?.map((s) => (
                <button
                  key={s}
                  className="a7suggest"
                  onClick={() => {
                    if (draft(s) !== false && !turns.at(-1).unsaved)
                      select(turns.at(-1));
                  }}
                >
                  {s}
                </button>
              ))}
          </div>
          <div className="a7foot">
            {settings.configured === false && (
              <p className="a7warn">The model has not been configured.</p>
            )}
            {error && (
              <p role="alert" className="a7warn">
                {error}
                <button aria-label="Dismiss" onClick={() => notify("")}>
                  <X />
                </button>
              </p>
            )}
            <div role="status">
              {stage || (!dirty && turns.length ? "Saved privately" : "")}
            </div>
            <fieldset disabled={busy} className="a7controls">
              <select
                aria-label="Conversation mode"
                value={mode}
                onChange={(e) => setMode(e.target.value)}
              >
                <option value="research">General Research</option>
                <optgroup label="Use for BAWASLU">
                  <option value="operational">Operational</option>
                  {settings.management && (
                    <option value="management">Management</option>
                  )}
                </optgroup>
              </select>
              <select
                aria-label="Sources"
                value={source}
                onChange={(e) => {
                  setSource(e.target.value);
                  setPublicQ("");
                  setVersions([]);
                  setRef(null);
                }}
              >
                <option value="web">Web only</option>
                <option value="mixed" disabled={!settings.radar}>
                  Web + SmartRadar
                </option>
                <option value="radar" disabled={!settings.radar}>
                  SmartRadar only
                </option>
                <option value="documents" disabled={!settings.documents}>
                  Document only
                </option>
                <option value="documents_web" disabled={!settings.documents}>
                  Document + web
                </option>
              </select>
              <select
                aria-label="Answer language"
                value={output}
                onChange={(e) => setOutput(e.target.value)}
              >
                <option value="">Auto language</option>
                {["English", "Indonesian", "Malay"].map((l) => (
                  <option key={l}>{l}</option>
                ))}
              </select>
            </fieldset>
            {docs && (
              <select
                disabled={busy}
                aria-label="Document versions"
                multiple
                value={versions}
                onChange={(e) => {
                  setVersions(
                    Array.from(e.target.selectedOptions, (o) => o.value),
                  );
                  setRef(null);
                }}
              >
                {library.map((d) => (
                  <option key={d.version_id} value={d.version_id}>
                    {d.title} · {d.version_label}
                  </option>
                ))}
              </select>
            )}
            {(["mixed", "documents_web"].includes(source) ||
              (files.length > 0 && source === "web")) && (
              <input
                className="a7public"
                disabled={busy}
                value={publicQ}
                onChange={(e) => setPublicQ(e.target.value)}
                placeholder="Optional public search only · exclude private information"
                aria-label="Separate public search"
              />
            )}
            <div className="a7input">
              {reference && (
                <button onClick={() => setRef(null)}>
                  <CornerDownRight />
                  {reference.title}
                  <X />
                </button>
              )}
              {!docs &&
                files.map((f) => (
                  <button
                    key={f.id}
                    disabled={busy}
                    onClick={() => detach(f.id)}
                  >
                    <FileText />
                    {f.title} · {f.truncated ? "Partial" : "Ready"}
                    <X />
                  </button>
                ))}
              <textarea
                ref={text}
                rows={2}
                maxLength={4000}
                value={q}
                disabled={busy}
                aria-label="Message AI-7"
                placeholder="Message AI-7…"
                onChange={(e) => setQ(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing &&
                    e.keyCode !== 229
                  ) {
                    e.preventDefault();
                    submit();
                  }
                }}
              />
              <div>
                <input
                  hidden
                  ref={upload}
                  type="file"
                  accept=".pdf,.docx,.txt"
                  onChange={(e) => {
                    const file = e.target.files[0];
                    if (file) attach(file);
                    e.target.value = "";
                  }}
                />
                {!docs && (
                  <button
                    disabled={busy}
                    title="PDF, DOCX or TXT"
                    onClick={() => upload.current.click()}
                  >
                    <Paperclip />
                    Upload document
                  </button>
                )}
                {["web", "mixed"].includes(source) && (
                  <button disabled={busy} onClick={() => attach(null)}>
                    <Link2 />
                    Add link
                  </button>
                )}
                {pending ? (
                  <button
                    className="a7send"
                    aria-label="Cancel"
                    onClick={() => controller.current?.abort()}
                  >
                    <Square />
                  </button>
                ) : (
                  <button
                    className="a7send"
                    aria-label="Send"
                    disabled={!q.trim() || busy || (docs && !versions.length)}
                    onClick={() => submit()}
                  >
                    <ArrowUp />
                  </button>
                )}
              </div>
            </div>
            <small>
              Check important claims and legal references before acting.
            </small>
          </div>
        </section>
      </div>
    </div>
  );
}
