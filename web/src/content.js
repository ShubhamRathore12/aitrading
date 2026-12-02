// All beginner-facing wording lives here so it is easy to edit in one place.

export const GLOSS = {
  R: 'The amount you risk on one trade (the distance to your stop-loss). +1R = you won what you risked, −1R = you lost it.',
  'Average R per trade': 'Also called expectancy. Above 0 means the strategy makes money over time; below 0 means it loses.',
  'Stop-loss': 'A price where the trade closes automatically if the market goes against you, limiting the loss to about 1R.',
  Target: 'A price where the trade closes to take profit. The starting strategy aims for 2R: win twice what it risks.',
  'Win rate': 'Share of trades that made money. You can win less than half the time and still profit if winners are bigger.',
  'Profit factor': 'Money won ÷ money lost. Above 1 makes money; this engine wants at least 1.1 on unseen data.',
  Drawdown: 'The biggest fall from a high point to a later low: the worst stretch you would have had to sit through.',
  'In-sample': 'The first 60% of history. The AI may study it to find weak spots.',
  'Out-of-sample': 'The last 40% of history, locked away from the AI. The honest test: did the idea work on data it was not built from?',
  Backtest: 'Replaying the strategy rules on past prices, candle by candle, including brokerage and slippage.',
  Slippage: 'Getting a slightly worse price than planned when the order fills. Charged on every simulated trade.',
  'Look-ahead bias': 'Accidental cheating: using a price that was not known yet at the time of the trade.',
  'MAE / MFE': 'How far a trade went against you (MAE) and in your favour (MFE) before it closed, in R.',
  'Walk-forward': 'Tune on one stretch of time, test on the next, slide forward and repeat. Checks the idea works in many periods.',
  'Monte Carlo': 'Shuffling the order of trades many times to see how bad an unlucky sequence could get.',
  'Paper trading': 'Running an approved strategy on new live prices with pretend money before any real money.',
  'Opening-range breakout': 'The starting strategy: mark the first hour’s high and low; buy if a later hour closes above the high, sell short if below the low.',
}

export const CHECKS = {
  lookahead: ['No peeking at the future', 'Re-runs with history cut off at 40 points. If a trade changes when future prices are hidden, it was cheating.'],
  out_of_sample: ['Profits on unseen data', 'Needs 30+ trades and profit factor ≥ 1.1 on the 40% of history the AI never saw.'],
  walk_forward: ['Works in different periods', 'Tunes on 120 days, tests on the next stretch, 6 times. At least 4 of 6 must make money.'],
  param_stability: ['Not fragile', 'Nudges each setting a little. Most nearby versions must also make money, or it was luck.'],
  cost_stress: ['Survives double costs', 'Doubles brokerage and slippage. It must still make money.'],
  monte_carlo: ['Survives bad luck', 'Shuffles trade order 1,000×. Worst losing stretch < 15R, chance of ending at a loss < 10%.'],
  beats_parent: ['Better than its parent', 'Must beat the version it was built from on unseen data.'],
}
export const checkName = (k) => (CHECKS[k] || [k])[0]

// the 8 stages of the loop; keys match the stage markers the server reports while a job runs
export const STAGES = [
  { k: 'data', icon: 'db', color: 'blue', t: 'Market data', w: 'Real NIFTY 50 prices', section: 'memory' },
  { k: 'strategy', icon: 'code', color: 'purple', t: 'Strategy', w: 'Rules: when to buy or sell', section: 'research' },
  { k: 'backtest', icon: 'candles', color: 'cyan', t: 'Backtest', w: 'Replay rules on past prices', section: 'evaluate' },
  { k: 'memory', icon: 'layers', color: 'orange', t: 'Trade memory', w: 'Every trade logged', section: 'memory' },
  { k: 'evaluate', icon: 'bars', color: 'orange', t: 'Evaluate', w: 'Find where it loses', section: 'evaluate' },
  { k: 'ai', icon: 'cpu', color: 'green', t: 'AI research', w: '4 agents, 1 new idea', section: 'research' },
  { k: 'validate', icon: 'shield', color: 'blue', t: 'Validate', w: 'Tests the AI never saw', section: 'validate' },
  { k: 'paper', icon: 'send', color: 'green', t: 'Paper → Live', w: 'Pretend money first', section: 'system' },
]

export const JOBS = {
  check: 'Run & check', fetch: 'Fetch data', validate: 'Validate', research: 'AI research round',
  paper_start: 'Start paper trading', paper_run: 'Update paper trading',
}
export const PLAN = {
  check: ['data', 'backtest', 'memory', 'validate', 'decision'],
  research: ['evaluate', 'ai:diagnose', 'ai:hypothesize', 'ai:code', 'ai:review', 'validate', 'decision'],
  validate: ['validate', 'decision'], fetch: ['data'], paper_start: ['paper'], paper_run: ['data', 'paper'],
}
export const NOW = {
  data: 'Downloading the latest NIFTY prices…',
  backtest: 'Replaying the strategy over 3 years of prices…',
  memory: 'Saving every trade to memory…',
  evaluate: 'Finding where the strategy loses money…',
  'ai:diagnose': 'AI is diagnosing the main problem…',
  'ai:hypothesize': 'AI is proposing one testable fix…',
  'ai:code': 'AI is writing the new strategy code…',
  'ai:review': 'A separate AI is reviewing the code…',
  validate: 'Running the independent tests on unseen data…',
  decision: 'Verdict ready',
  paper: 'Paper trading…',
}

export function friendlyWeak(w) {
  if (!w) return ''
  const v = w.value
  const m = {
    direction: v === 'long' ? 'Buy (long) trades' : 'Sell (short) trades',
    session: `Trades entered at ${v}`,
    regime: `${String(v).replace('_vol', '')}-volatility days`,
    weekday: `Trades on ${v}`,
    exit_reason: { stop: 'Trades that hit the stop-loss', target: 'Trades that hit the target', eod: 'Trades closed at end of day' }[v],
  }
  return m[w.field] || `${w.field} = ${v}`
}
