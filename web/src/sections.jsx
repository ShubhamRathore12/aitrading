import React, { Suspense, lazy } from 'react'
import { Panel, SectionTitle, Takeaway, Flow, FlowBox, Icon, PassMark } from './components/ui.jsx'
import { EquityCompare, Radar, Fan, Histogram, Scatter, WalkForward, VersionTree, Spark } from './components/charts.jsx'
import { CHECKS, GLOSS, checkName, friendlyWeak } from './content.js'
import { fmt, sgn, pct, rupee, RISK, short } from './api.js'

const TradeMap3D = lazy(() => import('./components/TradeMap3D.jsx'))
const Surface3D = lazy(() => import('./components/Surface3D.jsx'))
const Loading = () => <div className="loading"><span className="spin" /> loading 3D…</div>

const clamp = (v) => Math.max(0, Math.min(1, v ?? 0))
const norm = (v, lo, hi) => clamp((v - lo) / (hi - lo))
const wfFrac = (checks) => {
  const c = (checks || []).find((x) => x.name === 'walk_forward')
  const m = c?.detail?.match(/(\d+) of (\d+)/)
  return m ? +m[1] / +m[2] : 0
}
const checkOf = (d, k) => d?.validation?.checks?.find((c) => c.name === k)

/* ======================= 1. trade memory ======================= */
export function MemorySection({ d, ov }) {
  const rec = d?.record || {}
  const keys = ['id', 'symbol', 'strategy', 'direction', 'session', 'regime', 'entry_reason', 'entry_time', 'entry_price', 'exit_price',
    'spread_pts', 'slippage_pts', 'cost_pts', 'mae_r', 'mfe_r', 'r', 'exit_reason', 'tags']
  const shown = keys.filter((k) => k in rec)
  return (
    <section id="memory">
      <div className="wrap">
        <SectionTitle eyebrow="Step 1 – 3 · Data, backtest, memory" a="Every Trade Becomes " b="Training Data"
          lede="The engine can only learn from what it remembers."
          plain={<>The strategy is replayed on 3 years of real NIFTY 50 hourly prices. Every trade it would have taken is saved with <b>why</b> it entered, <b>how</b> it filled and <b>how far</b> it moved, not just whether it won. That record is what the AI studies later.</>} />
        <Panel color="blue" icon="layers" title="Trade Memory Pipeline" chip="every trade · every field">
          <Flow>
            <FlowBox color="cyan" icon="candles" t="Market candle" s="open · high · low · close" v={ov?.data?.bars ? `${ov.data.bars.toLocaleString()} hourly candles` : '–'} />
            <FlowBox color="purple" icon="target" t="Signal" s="strategy rule fired" v={d ? `${d.metrics_all.trades} signals → trades` : '–'} />
            <FlowBox color="blue" icon="send" t="Execution" s="fill · slippage · fees" v="next candle’s open, worse by slippage" />
            <FlowBox color="orange" icon="db" t="Trade record" s="MAE · MFE · exit" v={`${(ov?.memory?.trades || 0).toLocaleString()} stored`} />
            <FlowBox color="green" icon="cpu" t="Learning set" s="what the AI may see" v={d ? `${d.metrics_is.trades} trades (first 60%)` : '–'} />
          </Flow>
        </Panel>
        <div className="grid g2e" style={{ marginTop: 18 }}>
          <Panel color="orange" icon="doc" title="The Trade Record" sub="(latest trade)" info="The most recent simulated trade of the selected version, exactly as stored in data/trades.db.">
            <div className="code">
              <div className="ln"><span className="num">1</span><span><span className="p">trade</span> = {'{'}</span></div>
              {shown.map((k, i) => {
                const v = rec[k]
                const isNum = typeof v === 'number'
                return <div className="ln" key={k}><span className="num">{i + 2}</span><span>  <span className="k">"{k}"</span>: {isNum ? <span className="n">{v}</span> : <span className="s">"{String(v)}"</span>},</span></div>
              })}
              <div className="ln"><span className="num">{shown.length + 2}</span><span>{'}'}</span></div>
            </div>
          </Panel>
          <Panel color="purple" icon="layers" title="3D Trade Map" sub="(drag to rotate)" info="Each column is one time slice (left to right) and one entry hour (front to back). Taller = more trades. Green = made money on average, red = lost.">
            <div className="canvas3d"><Suspense fallback={<Loading />}>{d && <TradeMap3D tensor={d.tensor} />}</Suspense>
              <span className="hint">height = trades · colour = avg result · hover a column</span></div>
          </Panel>
        </div>
        <div className="grid g2e" style={{ marginTop: 18 }}>
          <Panel color="cyan" icon="search" title="MAE vs MFE" sub="(R units)" info={GLOSS['MAE / MFE']}>
            <div className="legend" style={{ marginBottom: 6 }}><span><i style={{ background: '#34d399' }} />made money</span><span><i style={{ background: '#f87171' }} />lost money</span></div>
            <Scatter pts={d?.scatter} />
            <p className="note">Each dot is a trade. Up = how far it went your way. Right = how far it went against you. Red dots high up were winners that turned into losers.</p>
          </Panel>
          <Panel color="orange" icon="bars" title="Outcome Distribution" sub="(R units)" info="How many trades ended at each result. Left of the dashed line lost money, right of it made money.">
            <Histogram hist={d?.hist} />
            <p className="note">Most trades end near −1R (stop-loss) or small. Profit needs enough trades reaching +2R on the right.</p>
          </Panel>
        </div>
        <Takeaway icon="db">Store why each trade was taken, how it filled and how it moved, not just whether it won.</Takeaway>
      </div>
    </section>
  )
}

/* ======================= 2. evaluator ======================= */
function MetricRows({ rows, mine, parent }) {
  return rows.map(([label, key, good, better, f]) => {
    const a = mine?.[key], b = parent?.[key]
    const m = Math.max(Math.abs(a || 0), Math.abs(b || 0), 1e-9)
    return (
      <div className="metricrow" key={key} title={parent ? `this ${f(a)} · parent ${f(b)}` : f(a)}>
        <span>{label}</span>
        <span className="bars">
          {parent && <i style={{ width: `${(Math.abs(b || 0) / m) * 100}%`, background: '#4f8cff' }} />}
          <i style={{ width: `${(Math.abs(a || 0) / m) * 100}%`, background: '#ff9a3c' }} />
          <span className="val">{f(a)}</span>
        </span>
        <span className={good(a) ? 'ok' : 'no'}><Icon name={good(a) ? 'check' : 'x'} size={15} stroke={2.6} /></span>
      </div>
    )
  })
}

// "Last 1 month" result: is this version making money right now? Shown next to the full gate.
function LastMonth({ d, versions, setCur }) {
  const lm = d?.validation?.last_month
  const all = (versions || []).filter((v) => v.last_month)
  if (!lm && !all.length) return null
  const m = lm?.data?.metrics, ys = lm?.data?.curve?.map((c) => c[1])
  return (
    <div className="grid g2" style={{ marginBottom: 18 }}>
      <Panel color={lm?.passed ? 'green' : 'red'} icon="calendar" title="Last 1 Month" sub={lm ? `(${lm.data.start} → ${lm.data.end})` : ''}
        info="How this version did over the most recent 30 days, after costs. Pass = 10+ trades, positive average, profit factor 1.1 or more.">
        {lm ? <>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 8 }}>
            <span className={`stamp ${lm.passed ? 'p' : 'f'}`}>{lm.passed ? 'PASSED' : 'FAILED'}</span>
            <span><b>{m.trades}</b> trades · <b className={m.expectancy_r > 0 ? 'ok' : 'no'}>{sgn(m.expectancy_r, 3)}R</b> avg · win {pct(m.win_rate)} · PF {fmt(m.profit_factor, 2)}</span>
          </div>
          <p style={{ margin: '4px 0 8px' }}>Risking ₹{RISK.toLocaleString('en-IN')} per trade, last month made <b className={m.total_r >= 0 ? 'ok' : 'no'}>{rupee(m.total_r * RISK)}</b> after costs.</p>
          {ys?.length > 1 && <Spark ys={[0, ...ys]} color={m.total_r >= 0 ? '#34d399' : '#f87171'} h={90} />}
          <p className="note">{lm.passed
            ? 'Working right now. But one month is only ~20 trades, which luck alone can produce, so going live still needs the full gate below.'
            : 'Not working right now: over the last month it lost money or traded too little.'}</p>
        </> : <p className="muted">Not checked yet. Press “Run &amp; check”.</p>}
      </Panel>
      <Panel color="blue" icon="bars" title="Last 1 Month · Every Version">
        <div className="rows">
          {all.map((v) => {
            const mm = v.last_month.data?.metrics || {}
            return <div className="r" key={v.version} style={{ cursor: 'pointer', fontWeight: v.version === d?.version ? 700 : 400 }} onClick={() => setCur?.(v.version)} title={v.last_month.detail}>
              <span>{short(v.version)} <span className="muted" style={{ fontSize: 12 }}>· {mm.trades} trades · <span className={mm.total_r >= 0 ? 'ok' : 'no'}>{sgn(mm.total_r, 2)}R ({rupee(mm.total_r * RISK)})</span></span></span>
              <PassMark ok={v.last_month.passed} /></div>
          })}
        </div>
        <p className="note">Click a version to open it. ✓ = profitable last month. Full approval also needs years of history to agree.</p>
      </Panel>
    </div>
  )
}

export function EvaluateSection({ d, ov, versions, surface, setCur }) {
  if (!d) return <section id="evaluate"><div className="wrap loading">Loading…</div></section>
  const o = d.metrics_oos, a = d.metrics_all, i = d.metrics_is, val = d.validation, ok = val?.approved
  const parentChecks = versions.find((v) => v.version === d.parent)?.checks
  const fp = (m, mo, checks) => m && [norm(m.expectancy_r, -0.1, 0.1), norm(m.win_rate, 0.3, 0.6), norm(-m.max_dd_r, -40, 0),
    norm(m.cvar5_r, -2, -0.5), norm(mo?.expectancy_r, -0.1, 0.1), wfFrac(checks)]
  const weakSrc = d.ticket?.diagnosis ? d.ticket : ov?.research
  const dg = weakSrc?.diagnosis
  const passed = val ? val.checks.filter((c) => c.passed).length : 0
  return (
    <section id="evaluate">
      <div className="wrap">
        <SectionTitle eyebrow="Step 4 · Evaluate" a="Find the Cracks " b="Before the Market Does"
          lede="Returns alone lie. The evaluator scores every angle."
          plain={<>A strategy can look fine overall and still hide a leak, like losing on every Monday. The evaluator scores <b>performance</b>, <b>risk</b> and <b>robustness</b> together, and points the AI at the biggest leak.</>} />
        <div className={`verdict ${ok ? 'good' : ''}`}>
          <div className="big">{val ? (ok ? '✅ Approved' : '❌ Rejected') : '⏳ Not tested'} · {d.version}</div>
          <div style={{ flex: 1, minWidth: 260 }}>
            <p>On the <b>{o.trades}</b> trades in data the AI never saw, it {o.expectancy_r >= 0 ? 'made' : 'lost'} <b>{Math.abs(o.expectancy_r).toFixed(3)}R per trade</b>.
              Risking ₹{RISK.toLocaleString('en-IN')} per trade that is about <b className={o.expectancy_r >= 0 ? 'ok' : 'no'}>{rupee(o.expectancy_r * RISK)}</b> per trade, <b className={o.total_r >= 0 ? 'ok' : 'no'}>{rupee(o.total_r * RISK)}</b> in total, after costs.
              {val && (ok ? ' It passed every test.' : ` Passed ${passed} of ${val.checks.length} tests.`)}
              {val?.last_month && <> Last 1 month: <b className={val.last_month.passed ? 'ok' : 'no'}>{val.last_month.passed ? 'passed' : 'failed'}</b>.</>}</p>
          </div>
        </div>
        <LastMonth d={d} versions={versions} setCur={setCur} />
        <div className="kpis">
          <div className="kpi"><div className="k"><abbr title={GLOSS['Out-of-sample']}>Unseen data</abbr></div><div className={`n ${o.expectancy_r > 0 ? 'ok' : 'no'}`}>{sgn(o.expectancy_r, 3)}R</div><div className="s">avg / trade · {o.trades} trades</div></div>
          <div className="kpi"><div className="k"><abbr title={GLOSS['In-sample']}>Studied data</abbr></div><div className={`n ${i.expectancy_r > 0 ? 'ok' : 'no'}`}>{sgn(i.expectancy_r, 3)}R</div><div className="s">avg / trade · {i.trades} trades</div></div>
          <div className="kpi"><div className="k"><abbr title={GLOSS['Win rate']}>Win rate</abbr></div><div className="n">{pct(a.win_rate)}</div><div className="s">profit factor {fmt(a.profit_factor, 2)}</div></div>
          <div className="kpi"><div className="k"><abbr title={GLOSS.R}>3-year total</abbr></div><div className={`n ${a.total_r > 0 ? 'ok' : 'no'}`}>{sgn(a.total_r, 1)}R</div><div className="s">{rupee(a.total_r * RISK)} at ₹{RISK}/trade</div></div>
          <div className="kpi"><div className="k"><abbr title={GLOSS.Drawdown}>Worst stretch</abbr></div><div className="n">{fmt(a.max_dd_r, 1)}R</div><div className="s">{a.longest_losing_streak} losses in a row max</div></div>
        </div>
        <div className="grid g2">
          <Panel color="blue" icon="bars" title={`Equity: ${short(d.parent) || 'start'} vs ${short(d.version)}`} sub="(running total of R)">
            <div className="legend" style={{ marginBottom: 8 }}>
              {d.parent && <span><i style={{ background: '#4f8cff' }} />{short(d.parent)} parent</span>}
              <span><i style={{ background: '#ff9a3c' }} />{short(d.version)} {d.parent ? 'AI version' : 'baseline'}</span>
            </div>
            <EquityCompare cmp={d.compare} isEnd={d.is_end} />
            <p className="note">Going up = making money. The shaded right part is the honest test: the AI never saw it.</p>
          </Panel>
          <Panel color="orange" icon="target" title="Fingerprint" sub={d.parent ? `${short(d.parent)} → ${short(d.version)}` : short(d.version)} info="Six scores from 0 (centre) to 1 (edge). Bigger shape = healthier strategy.">
            <Radar axes={['Return', 'Consistency', 'Drawdown ctl', 'Tail risk', 'Unseen data', 'Stability']}
              a={fp(a, o, val?.checks)} b={d.parent ? fp(d.parent_metrics, d.parent_metrics_oos, parentChecks) : null} />
            <p className="note">Orange = this version{d.parent ? ', blue = its parent' : ''}. A bigger shape is better on every axis.</p>
          </Panel>
        </div>
        <div className="grid g3" style={{ marginTop: 18 }}>
          <Panel color="blue" icon="bars" title="A. Performance">
            <MetricRows mine={a} parent={d.parent_metrics} rows={[
              ['Net result after costs', 'total_r', (v) => v > 0, 1, (v) => sgn(v, 1) + 'R'],
              ['Profit factor', 'profit_factor', (v) => v >= 1.1, 1, (v) => fmt(v, 2)],
              ['Avg R per trade', 'expectancy_r', (v) => v > 0, 1, (v) => sgn(v, 3)],
              ['Sharpe ratio', 'sharpe', (v) => v > 0.5, 1, (v) => fmt(v, 2)]]} />
          </Panel>
          <Panel color="orange" icon="alert" title="B. Risk">
            <MetricRows mine={a} parent={d.parent_metrics} rows={[
              ['Max drawdown', 'max_dd_r', (v) => v < 15, -1, (v) => fmt(v, 1) + 'R'],
              ['Longest losing streak', 'longest_losing_streak', (v) => v < 10, -1, (v) => String(v)],
              ['Win rate', 'win_rate', (v) => v > 0.4, 1, pct],
              ['Tail risk (worst 5%)', 'cvar5_r', (v) => v > -1.5, 1, (v) => fmt(v, 2) + 'R']]} />
          </Panel>
          <Panel color="purple" icon="layers" title="C. Robustness">
            {['out_of_sample', 'walk_forward', 'param_stability', 'cost_stress'].map((k) => {
              const c = checkOf(d, k)
              return <div className="metricrow" key={k} title={c?.detail}><span>{checkName(k)}</span><span className="val">{c ? c.detail.split(',')[0] : 'not tested'}</span>
                <span className={c?.passed ? 'ok' : 'no'}><Icon name={c?.passed ? 'check' : 'x'} size={15} stroke={2.6} /></span></div>
            })}
          </Panel>
        </div>
        <div className="grid g2" style={{ marginTop: 18 }}>
          <Panel color="green" icon="layers" title="Parameter Surface" sub="(3D, drag to rotate)" info="Average R per trade for many combinations of the strategy's two main settings. A broad high plateau is robust; a single spike is fragile luck.">
            <div className="canvas3d" style={{ height: 380 }}><Suspense fallback={<Loading />}>{surface ? <Surface3D s={surface} /> : <Loading />}</Suspense>
              <span className="hint">computed live from 81 backtests</span></div>
            <p className="note">Green = settings that made money, red = lost. Everything under the pale sheet loses. If the whole surface is below it, no small tweak of these settings will fix the strategy.</p>
          </Panel>
          <Panel color="red" icon="alert" title="Weakness Detected" chip="auto-diagnosis" chipColor="red">
            {dg ? <div className="weak">
              <div className="r"><b>Where</b><span>{dg.primary?.segment}</span></div>
              <div className="r"><b>Symptom</b><span className="warn">{dg.primary?.symptom}</span></div>
              <div className="r"><b>Cause</b><span className="no">{dg.primary?.likely_cause}</span></div>
              <div className="r"><b>Next</b><span className="ok">{weakSrc.hypothesis?.title}</span></div>
            </div> : <p className="muted">Run an AI research round to get a diagnosis.</p>}
            {(ov?.research?.weaknesses || []).length > 0 && <>
              <p className="note" style={{ marginTop: 14 }}>Biggest money leaks in the studied data:</p>
              {ov.research.weaknesses.map((w, k) => <div className="metricrow" key={k}><span>{friendlyWeak(w)}</span><span className="val">{w.trades} trades</span><span className="no" style={{ fontSize: 12 }}>{sgn(w.expectancy_r)}</span></div>)}
            </>}
          </Panel>
        </div>
        <Takeaway icon="target">A strategy can make money and still be fragile. Judge performance, risk and robustness together.</Takeaway>
      </div>
    </section>
  )
}

/* ======================= 3. research ======================= */
export function ResearchSection({ d, ov, versions, job, setCur }) {
  const st = job?.stages || [], last = st[st.length - 1], running = job?.running && job.action === 'research'
  const is = (k) => running && last === k, was = (k) => job?.action === 'research' && st.includes(k) && !is(k)
  const t = d?.ticket || {}, h = t.hypothesis, dg = t.diagnosis, rv = t.review
  const diffLines = (d?.diff || '').split('\n').filter((l) => l && !l.startsWith('---') && !l.startsWith('+++'))
  const changed = diffLines.filter((l) => /^[+-]/.test(l)).length
  const look = checkOf(d, 'lookahead')
  let n = 0
  return (
    <section id="research">
      <div className="wrap">
        <SectionTitle eyebrow="Step 5 · AI research" a="From Weakness " b="To Hypothesis"
          lede="Evidence in. One testable change out. Nothing guessed."
          plain={<>Four separate AI roles work like a small research team. One reads the evidence, one proposes <b>a single change</b>, one writes the code, and a separate reviewer checks it doesn’t cheat. The computer also checks the code before anything is tested.</>} />
        <div className="grid g2">
          <Panel color="blue" icon="team" title="Multi-Agent Research Loop" chip={running ? 'running' : 'idle'} chipColor={running ? 'orange' : 'gray'}>
            <Flow>
              <FlowBox color="orange" icon="bars" t="Evaluation engine" s="finds the weak spots" active={is('evaluate')} done={was('evaluate')} />
              <FlowBox color="orange" icon="cpu" t="AI research lead" s="plans · assigns · merges" v={(t.models || ov?.research?.models || []).join(', ') || 'Groq / Claude'} />
            </Flow>
            <div style={{ borderLeft: '1.5px dashed rgba(255,154,60,.5)', height: 18, margin: '0 50%' }} />
            <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit,minmax(120px,1fr))', gap: 10 }}>
              <FlowBox color="blue" icon="search" t="Diagnose" s="reads the evidence" active={is('ai:diagnose')} done={was('ai:diagnose')} />
              <FlowBox color="orange" icon="bulb" t="Hypothesize" s="one testable idea" active={is('ai:hypothesize')} done={was('ai:hypothesize')} />
              <FlowBox color="purple" icon="code" t="Code" s="writes the change" active={is('ai:code')} done={was('ai:code')} />
              <FlowBox color="green" icon="shield" t="Review" s="bias · logic · risk" active={is('ai:review')} done={was('ai:review')} />
            </div>
            <div style={{ borderLeft: '1.5px dashed rgba(255,154,60,.5)', height: 18, margin: '0 50%' }} />
            <FlowBox color="orange" icon="layers" t={`New candidate: ${ov?.research?.version || '–'}`} s="queued for backtest + validation" active={is('validate')} done={was('validate')} />
          </Panel>
          <Panel color="orange" icon="target" title={`Ticket · ${d?.version || ''}`} chip={h ? (d?.validation?.approved ? 'approved' : 'rejected') : 'baseline'} chipColor={h ? (d?.validation?.approved ? 'green' : 'red') : 'gray'}>
            {h ? <div className="ticket">
              <div className="it"><span className="num" style={{ background: '#f87171' }}>{++n}</span><div><h4 className="no">Issue</h4><p>{dg?.primary?.symptom}</p></div></div>
              <div className="it"><span className="num" style={{ background: '#ffb547' }}>{++n}</span><div><h4 className="warn">Hypothesis</h4><p><b>{h.title}.</b> {h.change}</p></div></div>
              <div className="it"><span className="num" style={{ background: '#a78bfa' }}>{++n}</span><div><h4 style={{ color: '#a78bfa' }}>Implementation</h4><p>{d.version} · {changed} lines changed</p></div></div>
              <div className="it"><span className="num" style={{ background: '#34d399' }}>{++n}</span><div><h4 className="ok">Review &amp; test</h4><p>{rv ? (rv.approved ? 'Reviewer approved: one change, no look-ahead.' : 'Reviewer objected: ' + (rv.issues || []).join('; ')) : '–'} {d.validation ? `Gate: ${d.validation.approved ? 'approved' : 'rejected (' + d.validation.failed.map(checkName).join(', ').toLowerCase() + ')'}.` : ''}</p></div></div>
            </div> : <p className="muted">{d?.version} is the hand-written starting strategy. {GLOSS['Opening-range breakout']} Pick an AI version (v2+) to see its ticket.</p>}
          </Panel>
        </div>
        <div className="grid g2" style={{ marginTop: 18 }}>
          <Panel color="purple" icon="code" title="Strategy Change" sub={d?.parent ? `${short(d.parent)} → ${short(d.version)}` : '(baseline source)'}>
            <div className="code">
              {(d?.diff ? diffLines : (d?.source || '').split('\n').slice(0, 60)).map((l, k) => {
                const cls = d?.diff ? (l.startsWith('+') ? 'add' : l.startsWith('-') ? 'del' : l.startsWith('@@') ? 'hunk' : '') : ''
                return <div key={k} className={`ln ${cls}`}><span className="num">{cls === 'add' ? '+' : cls === 'del' ? '−' : k + 1}</span><span>{d?.diff ? l.slice(1) || ' ' : l || ' '}</span></div>
              })}
            </div>
            {look && <div style={{ marginTop: 12 }}><span className={`chip ${look.passed ? 'green' : 'red'}`}>{look.passed ? '✓ no look-ahead · closed bars only' : '✕ look-ahead found'}</span></div>}
          </Panel>
          <Panel color="green" icon="tree" title="Version Tree" info="Every version and the version it was built from. Click one to inspect it.">
            <VersionTree versions={versions} current={d?.version} onPick={setCur} />
          </Panel>
        </div>
        <Takeaway icon="bulb">The agents don’t guess. They read the evidence, change one thing and prove it.</Takeaway>
      </div>
    </section>
  )
}

/* ======================= 4. validation ======================= */
export function ValidateSection({ d }) {
  const val = d?.validation, ck = (k) => checkOf(d, k)
  const mark = (c) => (c ? (c.passed ? 'p' : 'f') : undefined)
  const robust = ['param_stability', 'cost_stress', 'monte_carlo'].map(ck).filter(Boolean)
  const robustMark = robust.length ? (robust.every((c) => c.passed) ? 'p' : 'f') : undefined
  const wf = ck('walk_forward')?.data?.windows
  const faces = [
    ['db', 'blue', 'Generalization', 'works on data it never saw', ['out_of_sample']],
    ['calendar', 'orange', 'Stability', 'holds up across time windows', ['walk_forward']],
    ['gear', 'purple', 'Parameter robustness', 'small changes don’t break it', ['param_stability']],
    ['layers', 'cyan', 'Execution realism', 'spread, brokerage, slippage ×2', ['cost_stress']],
    ['shield', 'green', 'Independence', 'no peeking · the builder can’t approve it', ['lookahead']],
  ]
  return (
    <section id="validate">
      <div className="wrap">
        <SectionTitle eyebrow="Step 6 – 7 · Validate & decide" a="Never Let AI " b="Grade Its Own Work"
          lede="Every candidate faces tests it never saw while it was built."
          plain={<>These tests are plain code with fixed pass marks. The AI can’t see them or change them. <b>One failed test means rejected.</b> That sounds harsh, but most trading ideas that look good on past data are luck, and these tests are designed to catch exactly that.</>} />
        <Panel color="blue" icon="layers" title="The Validation Pipeline">
          <Flow>
            <FlowBox color="purple" icon="code" t="Candidate" s={d?.version} />
            <FlowBox color="cyan" icon="shield" t="No peeking" s="look-ahead test" mark={mark(ck('lookahead'))} title={ck('lookahead')?.detail} />
            <FlowBox color="blue" icon="layers" t="Out-of-sample" s="unseen data" mark={mark(ck('out_of_sample'))} title={ck('out_of_sample')?.detail} />
            <FlowBox color="blue" icon="bars" t="Walk-forward" s="rolling windows" mark={mark(ck('walk_forward'))} title={ck('walk_forward')?.detail} />
            <FlowBox color="red" icon="gear" t="Robustness" s="params · costs · luck" mark={robustMark} />
            <FlowBox color={val?.approved ? 'green' : 'red'} icon={val?.approved ? 'check' : 'x'} t={val ? (val.approved ? 'Approved' : 'Rejected') : 'Approve'} s="or reject" />
          </Flow>
          <div className="backline">IF REJECTED → BACK TO RESEARCH AGENTS</div>
        </Panel>
        <div className="grid g2e" style={{ marginTop: 18 }}>
          <Panel color="blue" icon="bars" title="Walk-Forward Windows" info={GLOSS['Walk-forward']}>
            <WalkForward windows={wf} />
            <p className="note">Blue = period used to tune the settings, orange = the next period it is tested on. Hover a row for its numbers. {ck('walk_forward')?.detail}</p>
          </Panel>
          <Panel color="orange" icon="dice" title="Monte Carlo Fan" sub="(120 reshuffles)" info={GLOSS['Monte Carlo']}>
            <Fan mc={d?.mc} />
          </Panel>
        </div>
        <div className="grid g2e" style={{ marginTop: 18 }}>
          <Panel color="blue" icon="doc" title="Validation Results">
            <div className="mono muted" style={{ fontSize: 12, letterSpacing: '.1em', marginBottom: 8 }}>CANDIDATE: <span style={{ color: '#eef2f8' }}>{d?.version?.toUpperCase()}</span></div>
            {val ? <div className="rows">
              {val.checks.map((c) => <div className="r" key={c.name} title={`${CHECKS[c.name]?.[1] || ''}\n${c.detail}`}>
                <span>{checkName(c.name)} <span className="muted" style={{ fontSize: 12 }}>· {c.detail.split(',')[0]}</span></span><PassMark ok={c.passed} /></div>)}
              {val.last_month && <div className="r" title={val.last_month.detail}><span>Last 1 month <span className="muted" style={{ fontSize: 12 }}>· {val.last_month.detail.split(',').slice(0, 2).join(',')} · info only</span></span><PassMark ok={val.last_month.passed} /></div>}
              <div className="r" style={{ paddingTop: 16 }}><b className="mono">FINAL STATUS:</b><span className={`stamp ${val.approved ? 'p' : 'f'}`}>{val.approved ? 'APPROVED' : 'REJECTED'}</span></div>
            </div> : <p className="muted">Not validated yet. Press “Run &amp; check”.</p>}
          </Panel>
          <Panel color="orange" icon="target" title="What Every Candidate Faces">
            <div className="faces">
              {faces.map(([ic, col, t, s, ks]) => {
                const cs = ks.map(ck).filter(Boolean)
                return <div className="f" key={t} style={{ '--c': `var(--${col})` }}><Icon name={ic} size={18} /><div><b>{t}</b><span>{s}</span></div>
                  <span className="m">{cs.length ? <PassMark ok={cs.every((c) => c.passed)} /> : <span className="muted">–</span>}</span></div>
              })}
            </div>
          </Panel>
        </div>
        <Takeaway icon="shield">A strategy moves forward only when it survives tests built to break it.</Takeaway>
      </div>
    </section>
  )
}

/* ======================= 5. complete system ======================= */
export function SystemSection({ d, ov }) {
  const ring = [['db', 'Market data', 'blue'], ['code', 'Strategy', 'purple'], ['candles', 'Backtest', 'cyan'], ['bars', 'Evaluate', 'orange'], ['cpu', 'AI research', 'green'], ['shield', 'Validate', 'amber']]
  const approved = (ov?.approved || []).length + (ov?.paper || []).length
  const paper = ov?.paper || []
  return (
    <section id="system">
      <div className="wrap">
        <SectionTitle eyebrow="Step 8 · Paper → live" a="The Loop That " b="Never Sleeps"
          lede="Research, test, learn, upgrade, with live trading kept separate."
          plain={<>Only a version that passes every test may trade, and even then it first trades <b>new live prices with pretend money</b> (paper trading). After 20+ paper trades over 20+ days that still make money, <b>you</b> decide whether it is ready. No broker is connected, so nothing real ever happens automatically.</>} />
        <Panel color="blue" icon="layers" title="The Complete System">
          <div className="system">
            <div className="ring">
              <svg width="340" height="340" style={{ position: 'absolute', inset: 0 }}><circle cx="170" cy="170" r="128" fill="none" stroke="rgba(255,154,60,.45)" strokeDasharray="4 6" className="dash-flow" /></svg>
              {ring.map(([ic, t, col], k) => { const a = -Math.PI / 2 + (k / ring.length) * Math.PI * 2
                return <div className="pillr" key={t} style={{ left: 170 + Math.cos(a) * 128, top: 170 + Math.sin(a) * 128 }}>
                  <span className="chip" style={{ '--cc': `var(--${col})`, fontSize: 11.5, padding: '7px 12px', display: 'inline-flex', gap: 6, alignItems: 'center', background: 'rgba(6,10,18,.95)', textTransform: 'none', letterSpacing: 0, fontFamily: 'Inter' }}><Icon name={ic} size={14} />{t}</span></div> })}
              <div className="core"><div className="hexcore" />RESEARCH &amp;<br />IMPROVEMENT</div>
            </div>
            <div style={{ textAlign: 'center' }}>
              <span className="chip">{short(ov?.research?.version) || 'next'}</span>
              <div className="diamond"><div>Pass<br />validation?<small>{approved} of {(ov?.counts && Object.values(ov.counts).reduce((x, y) => x + y, 0)) || 0} passed</small></div></div>
              <div className="mono" style={{ fontSize: 12 }}><span className="ok">YES →</span> live system <br /><span className="no">NO ↺</span> back to research · improve &amp; retest</div>
            </div>
            <div className="livesys">
              <Panel color="green" icon="send" title="Live System" chip="approved only" chipColor="green">
                {[['send', 'Execution engine', 'broker API (not connected)'], ['shield', 'Risk manager', 'size · limits · exposure'], ['monitor', 'Live monitor', 'drawdown · health · alerts'], ['db', 'Trade & model registry', 'versions · logs · audit']].map(([ic, t, s]) =>
                  <div key={t} className="fbox" style={{ '--c': 'var(--green)', marginTop: 10 }}><div className="t"><Icon name={ic} size={16} />{t}</div><div className="s">{s}</div></div>)}
              </Panel>
              <div className="lock"><div><Icon name="lock" size={22} /><br /><b>Locked.</b> {approved ? `${approved} version(s) approved: start paper trading from the version picker.` : 'No version has passed every test yet, so nothing may trade, not even on paper.'}</div></div>
            </div>
          </div>
        </Panel>
        <div className="grid g2e" style={{ marginTop: 18 }}>
          <Panel color="blue" icon="monitor" title="Paper Monitor" chip={paper.length ? 'running' : 'waiting'} chipColor={paper.length ? 'green' : 'gray'}>
            {paper.length ? paper.map((p) => <p key={p.version}><b>{p.version}</b> · {p.status} since {p.since}</p>)
              : <><Spark ys={d?.compare?.mine?.slice(-160)} color="#4f8cff" /><p className="note">Illustration: the last 160 days of {d?.version} in the backtest. Real paper results appear here once a version is approved and you start paper trading.</p></>}
          </Panel>
          <Panel color="orange" icon="target" title="Why It Works">
            <div className="why">
              {['Learns from real results', 'Proves every change first', 'Keeps live trading separate', 'Gets sturdier every loop'].map((x) => <div key={x}><span className="ok"><Icon name="check" size={18} stroke={2.6} /></span>{x}</div>)}
            </div>
            <p className="note" style={{ marginTop: 16 }}>Honest status: the starting breakout strategy has no reliable edge on hourly NIFTY, so every AI tweak so far has been rejected. That is the system working: it refuses to trust luck.</p>
          </Panel>
        </div>
        <Takeaway icon="loop">Research, test, learn, upgrade: the loop gets sturdier every round, and live money stays behind a gate.</Takeaway>
      </div>
    </section>
  )
}

export function GlossarySection() {
  return (
    <section id="glossary">
      <div className="wrap">
        <SectionTitle eyebrow="New here?" a="Words, " b="explained simply" />
        <Panel color="purple">
          <div className="gloss">{Object.entries(GLOSS).map(([k, v]) => <div key={k}><b>{k}</b><span>{v}</span></div>)}</div>
        </Panel>
      </div>
    </section>
  )
}
