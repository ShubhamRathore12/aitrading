import React, { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react'
import { getJSON, runAction, sgn, short } from './api.js'
import { JOBS, NOW, PLAN, friendlyWeak } from './content.js'
import { Icon, Panel } from './components/ui.jsx'
import { MemorySection, EvaluateSection, ResearchSection, ValidateSection, SystemSection, GlossarySection } from './sections.jsx'

const Hero3D = lazy(() => import('./components/Hero3D.jsx'))
const base = (s) => (s || '').split(':')[0]
const stageOf = (s) => ({ decision: 'validate' }[base(s)] || base(s))

function useJob(onDone) {
  const [job, setJob] = useState(null)
  const seen = useRef(0), polling = useRef(false), lines = useRef([])
  const poll = useCallback(async () => {
    if (polling.current) return
    polling.current = true
    try {
      for (;;) {
        const s = await getJSON('/api/job?since=' + seen.current)
        seen.current = s.total
        lines.current = [...lines.current, ...s.lines].slice(-800)
        setJob({ ...s, log: lines.current })
        if (!s.running) break
        await new Promise((r) => setTimeout(r, 1000))
      }
    } finally { polling.current = false }
    onDone?.()
  }, [onDone])
  const start = useCallback(async (action, version) => {
    seen.current = 0; lines.current = []
    const s = await runAction(action, version)
    setJob({ ...s, log: [] }); poll()
  }, [poll])
  useEffect(() => { getJSON('/api/job').then((s) => { if (s.running) { setJob({ ...s, log: [] }); poll() } }).catch(() => {}) }, [poll])
  return { job, start, setJob }
}

function Dock({ job, onClose }) {
  const [open, setOpen] = useState(false)
  if (!job) return null
  const last = job.stages?.[job.stages.length - 1]
  const plan = PLAN[job.action] || []
  const idx = Math.max(0, plan.indexOf(last))
  const w = job.running ? Math.round((100 * (idx + 0.5)) / plan.length) : 100
  const cls = job.running ? '' : job.rc === 0 ? 'okb' : 'bad'
  return (
    <div className={`dock ${cls}`}>
      <div className="row">
        <b>{JOBS[job.action]}{job.version ? ` · ${short(job.version)}` : ''}</b>
        <span className="now">
          {job.running ? <>{NOW[last] || 'Starting…'}</> : job.rc !== 0 ? <span className="no">Something went wrong. Open the log.</span>
            : job.verdict ? <>Verdict: <span className={`chip ${job.verdict === 'approved' ? 'green' : 'red'}`}>{job.verdict}</span> {job.month && <> · Last 1 month: <span className={`chip ${job.month.passed ? 'green' : 'red'}`}>{job.month.passed ? 'passed' : 'failed'}</span></>} <a href="#evaluate">see why ↓</a></> : 'Finished.'}
        </span>
        <span className="muted mono" style={{ fontSize: 12 }}>{job.running ? <><span className="spin" /> {Math.round(job.elapsed)}s</> : `${Math.round(job.elapsed)}s`}</span>
        <button className="linkbtn" onClick={() => setOpen(!open)}>{open ? 'hide log' : 'log'}</button>
        {!job.running && <button className="linkbtn" onClick={onClose}>close</button>}
      </div>
      <div className="bar"><i style={{ width: w + '%' }} /></div>
      {open && <pre ref={(el) => el && (el.scrollTop = el.scrollHeight)}>{(job.log || []).join('\n')}</pre>}
    </div>
  )
}

export default function App() {
  const [versions, setVersions] = useState([])
  const [ov, setOv] = useState(null)
  const [cur, setCur] = useState(null)
  const [d, setD] = useState(null)
  const [surface, setSurface] = useState(null)
  const [err, setErr] = useState(null)
  const curRef = useRef(null); curRef.current = cur

  const refresh = useCallback(async () => {
    const [v, o] = await Promise.all([getJSON('/api/versions'), getJSON('/api/overview')])
    setVersions(v); setOv(o)
    return v
  }, [])
  const loadDetail = useCallback(async (v) => {
    if (!v) return
    setD(null); setSurface(null)
    try {
      const det = await getJSON('/api/version/' + encodeURIComponent(v))
      if (curRef.current === v) setD(det)
      getJSON('/api/surface/' + encodeURIComponent(v)).then((s) => curRef.current === v && setSurface(s)).catch((e) => setSurface({ error: e.message }))
    } catch (e) { setErr(e.message) }
  }, [])

  const onDone = useCallback(async () => {
    const v = await refresh()
    setJobDoneVersion(v)
  }, [refresh])
  const { job, start, setJob } = useJob(onDone)
  const jobRef = useRef(null); jobRef.current = job
  function setJobDoneVersion(v) {
    const j = jobRef.current
    const target = j?.action === 'research' && j?.rc === 0 && v.length ? v[v.length - 1].version : curRef.current
    if (target === curRef.current) loadDetail(target); else setCur(target)
  }

  useEffect(() => {
    refresh().then((v) => {
      const want = location.hash.slice(1)
      setCur(v.some((x) => x.version === want) ? want : v[v.length - 1]?.version)
    }).catch((e) => setErr(e.message))
  }, [refresh])
  useEffect(() => { if (cur) { loadDetail(cur); history.replaceState(null, '', '#' + cur) } }, [cur, loadDetail])

  const run = async (action) => {
    if (action === 'research' && !confirm('Let the AI try one improvement?\n\nIt calls your Groq API (free quota) and takes 2–4 minutes. Watch the 3D engine and the research team light up.')) return
    try { await start(action, cur); window.scrollTo({ top: 0, behavior: 'smooth' }) } catch (e) { alert(e.message) }
  }
  const running = !!job?.running
  const st = job?.stages || []
  const active = running ? stageOf(st[st.length - 1]) : null
  const done = job ? [...new Set(st.map(stageOf))].filter((s) => s !== active) : []

  const liveText = (k) => {
    const dd = ov?.data || {}, m = ov?.memory || {}, r = ov?.research || {}, v = ov?.validation, c = ov?.counts || {}
    switch (k) {
      case 'data': return dd.error ? 'No data yet: press Run & check' : <><b>{(dd.bars || 0).toLocaleString()}</b> candles · to {String(dd.last || '').slice(0, 10)}</>
      case 'strategy': return <>Current: <b>{short(ov?.next_parent)}</b> · {versions.length} versions</>
      case 'backtest': return m.last_run ? <><b>{m.last_run.trades}</b> trades · <span className={m.last_run.expectancy_r > 0 ? 'ok' : 'no'}>{sgn(m.last_run.expectancy_r, 3)}R</span></> : 'not run yet'
      case 'memory': return <><b>{(m.trades || 0).toLocaleString()}</b> trades stored</>
      case 'evaluate': { const w = r.weaknesses?.[0]; return w ? <>Leak: {friendlyWeak(w)} <span className="no">{sgn(w.expectancy_r)}R</span></> : 'runs in AI rounds' }
      case 'ai': return r.hypothesis ? <>Idea: {r.hypothesis.title.slice(0, 48)}</> : 'no AI round yet'
      case 'validate': return v ? <>{short(v.version)}: {v.checks.filter((x) => x.passed).length}/{v.checks.length} passed · <span className={v.approved ? 'ok' : 'no'}>{v.approved ? 'approved' : 'rejected'}</span></> : 'not tested yet'
      case 'paper': { const a = (c.approved || 0) + (c.paper || 0); return a ? <><b>{a}</b> approved</> : 'locked until approved' }
      default: return ''
    }
  }
  const latest = ov?.validation
  const hex = useRef(Array.from({ length: 40 }, () => Math.random().toString(16).slice(2, 6)))

  return (
    <>
      <div className="topbar">
        <div className="wrap">
          <div className="brand"><span className={`dot ${running ? 'run' : ''}`} />Trading Engine</div>
          <nav className="navlinks">
            <a href="#memory">Memory</a><a href="#evaluate">Evaluate</a><a href="#research">AI research</a><a href="#validate">Validate</a><a href="#system">System</a><a href="#glossary">Glossary</a>
          </nav>
          <div className="right">
            <select className="vpick" value={cur || ''} onChange={(e) => setCur(e.target.value)} title="Pick a strategy version to inspect">
              {versions.map((v) => <option key={v.version} value={v.version}>{v.version} · {v.status}</option>)}
            </select>
            <button className="btn" disabled={running} onClick={() => run('check')}>▶ Run &amp; check</button>
            <button className="btn primary" disabled={running} onClick={() => run('research')}>✨ AI improve</button>
          </div>
        </div>
      </div>

      <section className="hero">
        <div className="wrap">
          <h1 className="title">Self-Improving<span className="hl">Trading Engine</span></h1>
          <p className="lede">It researches, tests and upgrades its own strategies for the NIFTY 50, and only trusts what survives tests the AI never saw.</p>
          {err && <p className="err">Can’t reach the engine: {err}. Is <code>python -m engine ui</code> running?</p>}
          <div className="scene">
            <div className="hexcol" style={{ left: 0 }}>{hex.current.map((h, i) => <div key={i}>{h}</div>)}</div>
            <div className="hexcol" style={{ right: 0, textAlign: 'right' }}>{hex.current.slice().reverse().map((h, i) => <div key={i}>{h}</div>)}</div>
            <Suspense fallback={<div className="loading" style={{ paddingTop: 260 }}><span className="spin" /> starting the engine…</div>}>
              {ov && <Hero3D liveText={liveText} activeStage={active} doneStages={done} running={running} />}
            </Suspense>
          </div>
          <div className="statusbar">
            <span className={`live ${running ? 'run' : ''}`}>● {running ? 'Engine running' : 'Engine idle'}</span><span className="sep">·</span>
            <span>{running ? (NOW[st[st.length - 1]] || JOBS[job.action]).replace('…', '') : latest ? `${short(latest.version)} ${latest.approved ? 'approved' : 'rejected'}` : 'no tests yet'}</span><span className="sep">·</span>
            <span>Paper mode · no live broker</span>
          </div>

          <div className="steps">
            <Panel color="orange" className="step"><div className="n">1</div><b>Test the strategy</b>
              <p>Downloads today’s prices, replays the selected version over 3 years and runs every test. About 5 seconds. Watch the engine light up.</p>
              <button className="btn" disabled={running} onClick={() => run('check')}>▶ Run &amp; check {short(cur)}</button></Panel>
            <Panel color="green" className="step"><div className="n">2</div><b>Let the AI improve it</b>
              <p>The AI team finds the biggest money leak, proposes one fix and writes a new version. 2–4 minutes, uses your free Groq quota.</p>
              <button className="btn primary" disabled={running} onClick={() => run('research')}>✨ Let AI improve it</button></Panel>
            <Panel color="blue" className="step"><div className="n">3</div><b>Read the verdict</b>
              <p>Every version gets a plain-English verdict: did it make money on data the AI never saw, and which tests did it pass?</p>
              <a className="btn" href="#evaluate" style={{ textDecoration: 'none' }}>See the verdict ↓</a></Panel>
          </div>
        </div>
      </section>

      <MemorySection d={d} ov={ov} />
      <EvaluateSection d={d} ov={ov} versions={versions} surface={surface} setCur={setCur} />
      <ResearchSection d={d} ov={ov} versions={versions} job={job} setCur={setCur} />
      <ValidateSection d={d} />
      <SystemSection d={d} ov={ov} />
      <GlossarySection />
      <footer>Educational project · not financial advice · no broker connected<br />
        <span className="mono">python -m engine ui</span> · classic page at <a href="/classic">/classic</a></footer>
      <Dock job={job} onClose={() => setJob(null)} />
    </>
  )
}
