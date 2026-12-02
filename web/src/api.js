let token = null

export async function getJSON(url) {
  const r = await fetch(url)
  const b = await r.json()
  if (!r.ok) throw new Error(b.error || String(r.status))
  return b
}

export async function runAction(action, version) {
  if (!token) token = (await getJSON('/api/token')).token
  const r = await fetch('/api/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Token': token },
    body: JSON.stringify({ action, version }),
  })
  const b = await r.json()
  if (!r.ok) throw new Error(b.error || String(r.status))
  return b
}

export const fmt = (x, d = 3) => (x == null || Number.isNaN(x) ? '–' : typeof x === 'number' ? x.toFixed(d) : x)
export const sgn = (x, d = 2) => (x == null ? '–' : (x > 0 ? '+' : '') + x.toFixed(d))
export const pct = (x) => (x == null ? '–' : (x * 100).toFixed(0) + '%')
export const RISK = 1000
export const rupee = (x) => (x == null ? '–' : (x < 0 ? '−' : '+') + '₹' + Math.abs(Math.round(x)).toLocaleString('en-IN'))
export const short = (v) => (v || '').replace(/^.*_(v\d+)$/, '$1')
