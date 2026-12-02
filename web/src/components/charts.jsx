import React, { useMemo, useState } from 'react'
import { fmt, sgn, rupee, RISK } from '../api.js'

const C = { blue: '#4f8cff', orange: '#ff9a3c', green: '#34d399', red: '#f87171', purple: '#a78bfa', grid: 'rgba(120,140,170,.14)', text: '#7d889b' }
const ext = (arr) => {
  let lo = Infinity, hi = -Infinity
  for (const v of arr) if (v != null && Number.isFinite(v)) { if (v < lo) lo = v; if (v > hi) hi = v }
  return lo === Infinity ? [0, 1] : lo === hi ? [lo - 1, hi + 1] : [lo, hi]
}
const path = (ys, x, y) => ys.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v ?? 0).toFixed(1)}`).join('')

function Axis({ W, H, pad, ticks, y }) {
  return ticks.map((t) => (
    <g key={t}>
      <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke={C.grid} strokeDasharray={t === 0 ? '0' : '3 4'} />
      <text x={pad.l - 6} y={y(t) + 3} fill={C.text} fontSize="10" textAnchor="end" fontFamily="JetBrains Mono">{t}R</text>
    </g>
  ))
}
const niceTicks = (lo, hi, n = 4) => {
  const step = Math.max(1, Math.ceil((hi - lo) / n / 5) * 5)
  const out = []; for (let t = Math.ceil(lo / step) * step; t <= hi; t += step) out.push(t)
  return out
}

/* Equity of this version vs its parent, with unseen-data shading and an underwater strip */
export function EquityCompare({ cmp, isEnd }) {
  const [hover, setHover] = useState(null)
  if (!cmp) return null
  const W = 640, H = 300, pad = { l: 40, r: 12, t: 12, b: 70 }, ih = H - pad.t - pad.b
  const n = cmp.dates.length
  const [lo, hi] = ext([...cmp.mine, ...(cmp.parent || []), 0])
  const x = (i) => pad.l + (i / Math.max(1, n - 1)) * (W - pad.l - pad.r)
  const y = (v) => pad.t + (1 - (v - lo) / (hi - lo)) * ih
  const split = cmp.dates.findIndex((d) => d > isEnd)
  const ddLo = Math.min(...cmp.drawdown, -1)
  const yd = (v) => H - 46 + (v / ddLo) * 36
  const months = cmp.dates.map((d, i) => [d, i]).filter(([d], i, a) => i > 0 && d.slice(0, 4) !== a[i - 1][0].slice(0, 4))
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" onMouseLeave={() => setHover(null)}
      onMouseMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); const px = ((e.clientX - r.left) / r.width) * W; const i = Math.round(((px - pad.l) / (W - pad.l - pad.r)) * (n - 1)); setHover(i >= 0 && i < n ? i : null) }}>
      <defs>
        <linearGradient id="eqfill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor={C.orange} stopOpacity=".35" /><stop offset="1" stopColor={C.orange} stopOpacity="0" /></linearGradient>
        <filter id="glow"><feGaussianBlur stdDeviation="2.2" result="b" /><feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
      </defs>
      {split > 0 && <g><rect x={x(split)} y={pad.t} width={W - pad.r - x(split)} height={ih} fill="rgba(255,255,255,.035)" />
        <text x={x(split) + 6} y={pad.t + 12} fill={C.text} fontSize="10" fontFamily="JetBrains Mono">UNSEEN BY AI →</text></g>}
      <Axis W={W} H={H} pad={pad} ticks={niceTicks(lo, hi)} y={y} />
      <path d={`${path(cmp.mine, x, y)}L${x(n - 1)},${y(lo)}L${x(0)},${y(lo)}Z`} fill="url(#eqfill)" />
      {cmp.parent && <path d={path(cmp.parent, x, y)} fill="none" stroke={C.blue} strokeWidth="1.8" filter="url(#glow)" />}
      <path d={path(cmp.mine, x, y)} fill="none" stroke={C.orange} strokeWidth="2" filter="url(#glow)" />
      <text x={pad.l} y={H - 52} fill={C.red} fontSize="9.5" fontFamily="JetBrains Mono" letterSpacing="1">UNDERWATER (DRAWDOWN)</text>
      {cmp.drawdown.map((v, i) => i % 2 ? null : <line key={i} x1={x(i)} x2={x(i)} y1={H - 46} y2={yd(v)} stroke={C.red} strokeOpacity=".55" />)}
      {months.map(([d, i]) => <text key={d} x={x(i)} y={H - 2} fill={C.text} fontSize="10" fontFamily="JetBrains Mono">{d.slice(0, 7)}</text>)}
      {hover != null && <g>
        <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={H - 10} stroke="rgba(255,255,255,.25)" />
        <circle cx={x(hover)} cy={y(cmp.mine[hover])} r="4" fill={C.orange} />
        <rect x={Math.min(x(hover) + 8, W - 190)} y={pad.t + 18} width="180" height={cmp.parent ? 50 : 36} rx="6" fill="rgba(6,10,18,.95)" stroke={C.grid} />
        <text x={Math.min(x(hover) + 16, W - 182)} y={pad.t + 34} fill="#cfd8e6" fontSize="11">{cmp.dates[hover]}</text>
        <text x={Math.min(x(hover) + 16, W - 182)} y={pad.t + 49} fill={C.orange} fontSize="11">this: {sgn(cmp.mine[hover], 1)}R ({rupee(cmp.mine[hover] * RISK)})</text>
        {cmp.parent && <text x={Math.min(x(hover) + 16, W - 182)} y={pad.t + 63} fill={C.blue} fontSize="11">parent: {sgn(cmp.parent[hover], 1)}R</text>}
      </g>}
    </svg>
  )
}

/* Radar "fingerprint" comparing two metric sets on 0..1 axes */
export function Radar({ axes, a, b }) {
  const S = 300, cx = S / 2, cy = S / 2 + 6, R = 92
  const pt = (i, v) => { const ang = -Math.PI / 2 + (i * 2 * Math.PI) / axes.length; return [cx + Math.cos(ang) * R * v, cy + Math.sin(ang) * R * v] }
  const poly = (vals) => vals.map((v, i) => pt(i, Math.max(0.04, Math.min(1, v))).join(',')).join(' ')
  return (
    <svg viewBox={`0 0 ${S} ${S}`} width="100%" style={{ maxWidth: 360, display: 'block', margin: '0 auto' }}>
      {[0.25, 0.5, 0.75, 1].map((r) => <polygon key={r} points={axes.map((_, i) => pt(i, r).join(',')).join(' ')} fill="none" stroke={C.grid} />)}
      {axes.map((ax, i) => { const [x, y] = pt(i, 1); const [lx, ly] = pt(i, 1.28); return <g key={ax}><line x1={cx} y1={cy} x2={x} y2={y} stroke={C.grid} /><text x={lx} y={ly} fill="#aab4c4" fontSize="10" textAnchor="middle" fontFamily="JetBrains Mono">{ax}</text></g> })}
      {b && <polygon points={poly(b)} fill="rgba(79,140,255,.16)" stroke={C.blue} strokeWidth="1.8" />}
      <polygon points={poly(a)} fill="rgba(255,154,60,.2)" stroke={C.orange} strokeWidth="2" />
    </svg>
  )
}

/* Monte Carlo fan: many reshuffled equity paths */
export function Fan({ mc }) {
  if (!mc) return null
  const W = 520, H = 260, pad = { l: 40, r: 10, t: 10, b: 24 }
  const all = mc.paths.flat()
  const [lo, hi] = ext([...all, 0])
  const n = mc.median.length
  const x = (i) => pad.l + (i / (n - 1)) * (W - pad.l - pad.r)
  const y = (v) => pad.t + (1 - (v - lo) / (hi - lo)) * (H - pad.t - pad.b)
  const finals = mc.paths.map((p) => p[p.length - 1])
  const lossShare = finals.filter((v) => v < 0).length / finals.length
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%">
        <Axis W={W} H={H} pad={pad} ticks={niceTicks(lo, hi, 5)} y={y} />
        {mc.paths.map((p, k) => <path key={k} d={path(p, x, y)} fill="none" stroke={k % 2 ? C.orange : C.purple} strokeOpacity=".28" strokeWidth=".9" />)}
        <path d={path(mc.median, x, y)} fill="none" stroke="#fff" strokeWidth="2.2" />
        <circle cx={x(n - 1)} cy={y(mc.median[n - 1])} r="4" fill="#fff" />
        {[0, Math.round(mc.n / 2), mc.n].map((t, i) => <text key={i} x={pad.l + (i / 2) * (W - pad.l - pad.r)} y={H - 6} fill={C.text} fontSize="10" textAnchor={i === 2 ? 'end' : i ? 'middle' : 'start'} fontFamily="JetBrains Mono">{t} trades</text>)}
      </svg>
      <p className="note">White line = typical outcome. In <b className={lossShare > 0.1 ? 'no' : 'ok'}>{Math.round(lossShare * 100)}%</b> of the 120 reshuffles the strategy ended at a loss (limit: 10%).</p>
    </>
  )
}

/* Histogram of trade results in R */
export function Histogram({ hist }) {
  if (!hist) return null
  const W = 520, H = 230, pad = { l: 10, r: 10, t: 14, b: 26 }
  const n = hist.counts.length, max = Math.max(...hist.counts, 1)
  const bw = (W - pad.l - pad.r) / n
  const pts = hist.counts.map((c, i) => [pad.l + bw * (i + 0.5), H - pad.b - (c / max) * (H - pad.t - pad.b)])
  const smooth = pts.map((p, i) => `${i ? 'L' : 'M'}${p[0]},${p[1]}`).join('')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%">
      {hist.counts.map((c, i) => {
        const left = hist.edges[i], h = (c / max) * (H - pad.t - pad.b), neg = left < 0
        return <g key={i}>
          <rect x={pad.l + bw * i + 2} y={H - pad.b - h} width={bw - 4} height={h} rx="2" fill={neg ? 'rgba(248,113,113,.35)' : 'rgba(52,211,153,.3)'} stroke={neg ? C.red : C.green} />
          {c > 0 && <text x={pad.l + bw * (i + 0.5)} y={H - pad.b - h - 4} fill={C.text} fontSize="9.5" textAnchor="middle">{c}</text>}
        </g>
      })}
      <path d={smooth} fill="none" stroke={C.orange} strokeWidth="1.6" strokeOpacity=".8" />
      {hist.edges.filter((e, i) => i < n && Number.isInteger(e)).map((e) => {
        const i = hist.edges.indexOf(e)
        return <text key={e} x={pad.l + bw * i} y={H - 8} fill={C.text} fontSize="10" textAnchor="middle" fontFamily="JetBrains Mono">{e}R</text>
      })}
      <line x1={pad.l + bw * hist.edges.indexOf(0)} x2={pad.l + bw * hist.edges.indexOf(0)} y1={pad.t} y2={H - pad.b} stroke="#fff" strokeDasharray="3 3" strokeOpacity=".5" />
    </svg>
  )
}

/* MAE vs MFE scatter */
export function Scatter({ pts }) {
  if (!pts) return null
  const W = 520, H = 250, pad = { l: 34, r: 10, t: 10, b: 30 }
  const xm = 1.3, ym = 3.2
  const x = (v) => pad.l + (Math.min(v, xm) / xm) * (W - pad.l - pad.r)
  const y = (v) => H - pad.b - (Math.min(Math.max(v, 0), ym) / ym) * (H - pad.t - pad.b)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%">
      {[0, 1, 2, 3].map((t) => <g key={t}><line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke={C.grid} strokeDasharray="3 4" /><text x={pad.l - 6} y={y(t) + 3} fill={C.text} fontSize="10" textAnchor="end" fontFamily="JetBrains Mono">{t}R</text></g>)}
      {[0, 0.5, 1].map((t) => <text key={t} x={x(t)} y={H - 14} fill={C.text} fontSize="10" textAnchor="middle" fontFamily="JetBrains Mono">{t}R</text>)}
      <text x={(W + pad.l) / 2} y={H - 1} fill={C.text} fontSize="9.5" textAnchor="middle" fontFamily="JetBrains Mono">WORST MOVE AGAINST (MAE) →</text>
      <line x1={x(0)} y1={y(0)} x2={x(1.3)} y2={y(1.3)} stroke="rgba(255,255,255,.18)" strokeDasharray="4 4" />
      {pts.map((p, i) => <circle key={i} cx={x(p.mae)} cy={y(p.mfe)} r="3" fill={p.r > 0 ? C.green : C.red} fillOpacity=".7" />)}
    </svg>
  )
}

/* Walk-forward windows: train (blue) then test (orange) along a timeline */
export function WalkForward({ windows }) {
  if (!windows?.length) return <p className="muted">Press “Validate” on this version to draw its walk-forward windows.</p>
  const toT = (s) => new Date(s).getTime()
  const rows = windows.map((w) => { const [a, b] = w.train.split('..'), [c, d] = w.test.split('..'); return { ...w, a: toT(a), b: toT(b), c: toT(c), d: toT(d) } })
  const t0 = Math.min(...rows.map((r) => r.a)), t1 = Math.max(...rows.map((r) => r.d))
  const W = 540, rowH = 28, pad = { l: 34, r: 34, t: 22 }, H = pad.t + rows.length * rowH + 26
  const x = (t) => pad.l + ((t - t0) / (t1 - t0)) * (W - pad.l - pad.r)
  const years = []; for (let yv = new Date(t0).getFullYear() + 1; yv <= new Date(t1).getFullYear(); yv++) years.push(yv)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%">
      <text x={pad.l} y={12} fill={C.blue} fontSize="10" fontFamily="JetBrains Mono" letterSpacing="1">TRAIN</text>
      <text x={pad.l + 46} y={12} fill={C.orange} fontSize="10" fontFamily="JetBrains Mono" letterSpacing="1">TEST</text>
      {rows.map((r, i) => {
        const yy = pad.t + i * rowH
        return <g key={i}>
          <text x={0} y={yy + 15} fill="#aab4c4" fontSize="11" fontFamily="JetBrains Mono">W{i + 1}</text>
          <rect x={pad.l} y={yy + 4} width={W - pad.l - pad.r} height={rowH - 10} fill="rgba(255,255,255,.03)" rx="3" />
          <rect x={x(r.a)} y={yy + 4} width={Math.max(2, x(r.b) - x(r.a))} height={rowH - 10} fill={C.blue} fillOpacity=".75" rx="2" />
          <rect x={x(r.c)} y={yy + 4} width={Math.max(2, x(r.d) - x(r.c))} height={rowH - 10} fill={C.orange} fillOpacity=".85" rx="2" />
          <circle cx={W - 14} cy={yy + 13} r="8" fill={r.passed ? C.green : C.red} />
          <text x={W - 14} y={yy + 17} fill="#04060a" fontSize="11" fontWeight="800" textAnchor="middle">{r.passed ? '✓' : '✕'}</text>
          <title>{`Window ${i + 1}: tuned on ${r.train}, tested on ${r.test}: ${r.trades} trades, ${sgn(r.expectancy_r, 3)}R avg`}</title>
        </g>
      })}
      {years.map((yv) => { const t = new Date(`${yv}-01-01`).getTime(); return <text key={yv} x={x(t)} y={H - 6} fill={C.text} fontSize="10" textAnchor="middle" fontFamily="JetBrains Mono">{yv}</text> })}
    </svg>
  )
}

/* Version tree: parent links with status colours */
export function VersionTree({ versions, current, onPick }) {
  const byName = Object.fromEntries(versions.map((v) => [v.version, v]))
  const depth = (v) => { let d = 0, p = byName[v]?.parent; while (p && d < 8) { d++; p = byName[p]?.parent } return d }
  const rows = versions.map((v, i) => ({ ...v, i, d: depth(v.version) }))
  const rowH = 46, W = 340, H = rows.length * rowH + 10
  const col = (s) => (['approved', 'paper', 'live_ready'].includes(s) ? C.green : s === 'rejected' ? C.red : C.orange)
  const px = (r) => 24 + r.d * 54
  const py = (r) => 22 + r.i * rowH
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%">
      {rows.map((r) => { const p = rows.find((q) => q.version === r.parent); if (!p) return null
        return <path key={r.version + 'l'} d={`M${px(p)},${py(p)} C${px(p)},${py(r)} ${px(p)},${py(r)} ${px(r)},${py(r)}`} fill="none" stroke={col(r.status)} strokeOpacity=".55" strokeWidth="2" /> })}
      {rows.map((r) => (
        <g key={r.version} onClick={() => onPick(r.version)} style={{ cursor: 'pointer' }}>
          <circle cx={px(r)} cy={py(r)} r={r.version === current ? 11 : 8} fill="#04060a" stroke={col(r.status)} strokeWidth="3" />
          {r.version === current && <circle cx={px(r)} cy={py(r)} r="16" fill="none" stroke={col(r.status)} strokeOpacity=".4" strokeDasharray="3 3" />}
          <text x={px(r) + 20} y={py(r) - 2} fill="#eef2f8" fontSize="13" fontWeight="600">{r.version.replace(/^.*_/, '')}</text>
          <text x={px(r) + 20} y={py(r) + 13} fill={col(r.status)} fontSize="10.5">{r.status}{r.title ? ' · ' + r.title.slice(0, 30) : ''}</text>
        </g>
      ))}
    </svg>
  )
}

export function Spark({ ys, color = C.blue, h = 110 }) {
  if (!ys?.length) return null
  const W = 520
  const [lo, hi] = ext(ys)
  const x = (i) => (i / (ys.length - 1)) * W
  const y = (v) => 6 + (1 - (v - lo) / (hi - lo)) * (h - 12)
  return (
    <svg viewBox={`0 0 ${W} ${h}`} width="100%" preserveAspectRatio="none" style={{ height: h }}>
      <defs><linearGradient id="spk" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor={color} stopOpacity=".35" /><stop offset="1" stopColor={color} stopOpacity="0" /></linearGradient></defs>
      <path d={`${path(ys, x, y)}L${W},${h}L0,${h}Z`} fill="url(#spk)" />
      <path d={path(ys, x, y)} fill="none" stroke={color} strokeWidth="2" />
    </svg>
  )
}

export function useMemoSafe(fn, deps) { return useMemo(fn, deps) } // eslint helper
export { fmt }
