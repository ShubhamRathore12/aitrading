import React from 'react'

const P = {
  db: <><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5" /><path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" /></>,
  code: <><path d="m8 7-5 5 5 5" /><path d="m16 7 5 5-5 5" /><path d="m14 4-4 16" /></>,
  candles: <><path d="M6 3v4M6 15v6M18 3v8M18 17v4M12 5v3M12 16v3" /><rect x="4" y="7" width="4" height="8" rx="1" /><rect x="16" y="11" width="4" height="6" rx="1" /><rect x="10" y="8" width="4" height="8" rx="1" /></>,
  layers: <><path d="m12 3 9 5-9 5-9-5 9-5Z" /><path d="m3 13 9 5 9-5" /><path d="m3 17.5 9 5 9-5" opacity=".5" /></>,
  bars: <><path d="M5 20v-6M10 20V9M15 20v-9M20 20V4" /></>,
  cpu: <><rect x="6" y="6" width="12" height="12" rx="2" /><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" /><text x="12" y="14.5" fontSize="6" textAnchor="middle" fill="currentColor" stroke="none" fontWeight="700">AI</text></>,
  shield: <><path d="M12 3 4 6v6c0 4.5 3.4 8 8 9 4.6-1 8-4.5 8-9V6l-8-3Z" /><path d="m8.5 12 2.5 2.5 4.5-5" /></>,
  send: <><path d="m22 2-7 20-4-9-9-4 20-7Z" /><path d="M22 2 11 13" /></>,
  search: <><circle cx="11" cy="11" r="7" /><path d="m21 21-4.5-4.5" /></>,
  bulb: <><path d="M9 18h6M10 21h4" /><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3Z" /></>,
  check: <><path d="m5 12 5 5 9-10" /></>,
  x: <><path d="M6 6l12 12M18 6 6 18" /></>,
  target: <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1.5" /></>,
  alert: <><path d="M12 3 2 20h20L12 3Z" /><path d="M12 10v4M12 17.5v.5" /></>,
  doc: <><path d="M6 2h9l5 5v15H6z" /><path d="M14 2v6h6M9 13h7M9 17h7" /></>,
  flask: <><path d="M9 3h6M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2h12.4a1.5 1.5 0 0 0 1.3-2L14 9V3" /><path d="M7 15h10" /></>,
  gauge: <><path d="M3 18a9 9 0 1 1 18 0" /><path d="m12 18 4-6" /></>,
  loop: <><path d="M21 12a9 9 0 1 1-3-6.7L21 8" /><path d="M21 3v5h-5" /></>,
  tree: <><circle cx="6" cy="5" r="2.5" /><circle cx="6" cy="19" r="2.5" /><circle cx="18" cy="12" r="2.5" /><path d="M6 7.5v9M6 10c0 2 2 2 9.5 2" /></>,
  dice: <><rect x="4" y="4" width="16" height="16" rx="3" /><circle cx="9" cy="9" r="1" fill="currentColor" /><circle cx="15" cy="15" r="1" fill="currentColor" /><circle cx="15" cy="9" r="1" fill="currentColor" /><circle cx="9" cy="15" r="1" fill="currentColor" /></>,
  team: <><circle cx="9" cy="8" r="3" /><circle cx="17" cy="9" r="2.5" /><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M15 14.5c3 0 6 1.8 6 5" /></>,
  lock: <><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></>,
  monitor: <><rect x="3" y="4" width="18" height="13" rx="2" /><path d="M8 21h8M12 17v4M6 13l3-3 3 2 5-5" /></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></>,
  gear: <><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" /></>,
}

export function Icon({ name, size = 18, stroke = 1.8 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={stroke}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{P[name] || P.doc}</svg>
  )
}

export function Panel({ color = 'blue', icon, title, sub, chip, chipColor, info, children, style, className = '' }) {
  return (
    <div className={`panel ${color} ${className}`} style={style}>
      {title && (
        <div className="panel-h">
          {icon && <span className="ico"><Icon name={icon} size={20} /></span>}
          <h3>{title}{sub && <small>{sub}</small>}</h3>
          {info && <span className="info" title={info}>?</span>}
          {chip && <span className={`chip ${chipColor || ''}`}>{chip}</span>}
        </div>
      )}
      {children}
    </div>
  )
}

export function SectionTitle({ eyebrow, a, b, lede, plain, id }) {
  return (
    <div id={id}>
      {eyebrow && <div className="eyebrow">{eyebrow}</div>}
      <h2 className="title">{a}<span className="hl">{b}</span></h2>
      {lede && <p className="lede">{lede}</p>}
      {plain && <div className="plain"><span className="tag">IN PLAIN WORDS</span><span>{plain}</span></div>}
    </div>
  )
}

export function Takeaway({ icon = 'target', children }) {
  return (
    <div className="takeaway">
      <b><Icon name={icon} size={26} /> Key Takeaway:</b>
      <span>{children}</span>
    </div>
  )
}

export function FlowBox({ color = 'blue', icon, t, s, v, mark, active, done, title }) {
  return (
    <div className={`fbox ${active ? 'active' : ''} ${done ? 'done' : ''}`} style={{ '--c': `var(--${color})` }} title={title}>
      {mark && <span className={`mark ${mark}`}>{mark === 'p' ? '✓' : '✕'}</span>}
      <div className="t">{icon && <Icon name={icon} size={16} />}{t}</div>
      {s && <div className="s">{s}</div>}
      {v && <div className="v">{v}</div>}
    </div>
  )
}

export function Arrow() {
  return (
    <div className="arrow">
      <svg width="22" height="10" viewBox="0 0 22 10"><path className="dash-flow" d="M0 5h17" stroke="currentColor" strokeWidth="1.6" fill="none" /><path d="m15 1 5 4-5 4" stroke="currentColor" strokeWidth="1.6" fill="none" /></svg>
    </div>
  )
}

export function Flow({ children }) {
  const items = React.Children.toArray(children)
  return (
    <div className="flowrow">
      {items.map((c, i) => <React.Fragment key={i}>{c}{i < items.length - 1 && <Arrow />}</React.Fragment>)}
    </div>
  )
}

export function PassMark({ ok }) {
  return <span className={`passmark ${ok ? 'p' : 'f'}`}><Icon name={ok ? 'check' : 'x'} size={14} stroke={2.6} />{ok ? 'PASS' : 'FAIL'}</span>
}
