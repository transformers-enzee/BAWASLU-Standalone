import {useEffect, useState} from 'react';
import ReactMarkdown from 'react-markdown';

async function request(path, options = {}) {
  const res = await fetch('/api/ai-6/pilot' + path, {
    ...options, headers: {
      Authorization: 'Bearer ' + (window.localStorage.getItem('bawaslu_access_token') || ''),
      ...(options.headers || {})
    }
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'AI6 request failed (' + res.status + ')');
  return data;
}
function safeUrl(value) {
  try {
    const parsed = new URL(value);
    return parsed.protocol === 'https:' && !parsed.username && !parsed.password ? parsed.href : null;
  } catch { return null; }
}
function Answer({result}) {
  const a = result.answer;
  const rows = result.sources || [];
  const urls = new Set(rows.map(s => safeUrl(s.resolved_url || s.url)).filter(Boolean));
  const byId = new Map(rows.map(s => [s.id, s]));
  const renderText = value => String(value || '').replace(/\[\[([A-Z0-9:_-]{3,80})\]\]/g,
    (_, id) => byId.has(id) ? '[' + id + '](#ai6-source-' + id + ')' : '[unverified citation]');
  const markdown = value => <ReactMarkdown skipHtml components={{
    a: ({href, children}) => {
      const local = href?.startsWith('#ai6-source-') && byId.has(href.slice(12));
      const external = urls.has(safeUrl(href));
      return local || external ? <a href={local ? href : safeUrl(href)}
        target={local ? undefined : '_blank'} rel="noopener noreferrer" className="text-blue-800 underline">{children}</a> : <span>{children}</span>;
    },
    img: () => null
  }}>{renderText(value)}</ReactMarkdown>;
  return <section className="space-y-3 rounded-xl border bg-white p-5" data-testid="ai6-result">
    <p className="text-sm text-slate-600">Research: {result.research_status} · Answer: {result.synthesis_status} · Readable public sources: {result.read_public_count}</p>
    {a ? <div className="prose prose-sm max-w-none">
      {a.title && <h2>{a.title}</h2>}{markdown(a.body)}
      {a.draft && <section><h3>Draft for review</h3>{markdown(a.draft)}</section>}
      {!!a.table?.columns?.length && <div className="overflow-x-auto"><table><thead><tr>{a.table.columns.map((c,i)=><th key={i}>{markdown(c)}</th>)}</tr></thead>
        <tbody>{(a.table.rows||[]).map((r,i)=><tr key={i}>{r.map((c,j)=><td key={j}>{markdown(c)}</td>)}</tr>)}</tbody></table></div>}
      {!!a.open_questions?.length && <section><h3>Open questions</h3>{a.open_questions.map((q,i)=><div key={i}>{markdown(q)}</div>)}</section>}
    </div> : <p role="status">No verified answer is available for this request. Check the research and answer statuses above.</p>}
    <details open className="rounded border p-3">
      <summary className="font-semibold">Research trail</summary>
      {!rows.length && <p>No readable public sources were retrieved.</p>}
      {rows.map(s => <article key={s.id} id={'ai6-source-' + s.id} className="mt-2 border-t pt-2">
        <strong>{s.title || s.id}</strong><p className="text-xs">{s.id} · {s.read_status} · Published: {s.published_at || 'unknown'}</p>
        {safeUrl(s.resolved_url || s.url) && <a className="text-blue-800 underline" href={safeUrl(s.resolved_url || s.url)} target="_blank" rel="noopener noreferrer">Open original source</a>}
      </article>)}
    </details>
    <p className="text-xs text-slate-500">Public pilot only. Verify evidence before official decisions. No internal data, documents or actions.</p>
  </section>;
}
export default function AI6Assistant() {
  const [prompts, setPrompts] = useState([]);
  const [selected, setSelected] = useState('');
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    request('').then(data => { if (active) { setPrompts(data.prompts || []); setSelected(data.prompts?.[0]?.id || ''); } })
      .catch(e => { if (active) setError(e.message); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  async function submit(e) {
    e.preventDefault();
    if (busy || !selected) return;
    setBusy(true); setError(''); setResult(null);
    try { setResult(await request('/chat', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({prompt_id: selected})})); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <main className="mx-auto max-w-4xl space-y-4 p-6">
    <header><h1 className="text-2xl font-bold">AI-6 Assistant — Public research pilot</h1>
      <p className="text-slate-600">Evaluate autonomous public research and cited answers. Free-text conversations and internal knowledge are not yet enabled.</p></header>
    {loading && <p role="status">Loading approved public prompts…</p>}
    {error && <p role="alert" className="rounded bg-red-50 p-3 text-red-800">{error}</p>}
    {!!prompts.length && <form onSubmit={submit} className="space-y-3 rounded-xl border bg-white p-4">
      <label htmlFor="ai6-prompt" className="block font-semibold">Public test question</label>
      <select id="ai6-prompt" value={selected} onChange={e=>setSelected(e.target.value)} disabled={busy} className="w-full rounded border p-2">
        {prompts.map(p=><option key={p.id} value={p.id}>{p.question}</option>)}
      </select>
      <button disabled={busy || !selected} className="rounded bg-[#7d1c24] px-4 py-2 text-white disabled:opacity-50">{busy ? 'Researching and preparing answer…' : 'Ask AI-6'}</button>
    </form>}
    {busy && <p role="status">Processing the public test question. No internal records are being queried.</p>}
    {result && <Answer result={result}/>}
  </main>;
}
