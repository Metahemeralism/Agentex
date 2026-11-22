// Pure logic for the paper health pane, status line and toasts: no engine calls, so it is unit-testable.
// Each AgenTeX check writes .agentex/status/<tool>.json; the compile loop writes .agentex/build-state.json.
import type { Check, CheckStatus } from '../types'

import { BLUE, type Row } from './frames'

// The checks a paper can have, in the order a "not run yet" list reads best.
export const EXPECTED = [
  'build', 'preflight', 'citations', 'cite-claims', 'numbers', 'provenance', 'repro', 'smoke',
  'settings', 'consistency', 'figures', 'arxiv-html', 'review',
]
const RANK: Record<CheckStatus, number> = { fail: 0, warn: 1, ok: 2 }
// Glyph and word carry the status; colour only repeats it, from the person's Claude Code theme.
const GLYPH: Record<CheckStatus, string> = { fail: '✗', warn: '!', ok: '✓' }
const COLOR: Record<CheckStatus, string> = { fail: 'error', warn: 'warning', ok: 'success' }
// Claude Code's own tree under a tool call: the first child on a ⎿ branch, the rest indented to match.
const BRANCH = '  ⎿  '
const INDENT = ' '.repeat(BRANCH.length)
export const PASSING = 'passing' // the folded "✓ n passing" row's key
// What a person reads; status files keep the short tool ids.
export const LABEL: Record<string, string> = {
  build: 'Build', preflight: 'Submission rules', citations: 'Citations', 'cite-claims': 'Cited claims',
  numbers: 'Numbers', provenance: 'Figure sources', repro: 'Repro table', smoke: 'Clean rerun',
  settings: 'Settings', consistency: 'Claims vs code', figures: 'Figures', 'arxiv-html': 'arXiv HTML',
  review: 'Review issues',
}
export const label = (tool: string) => LABEL[tool] ?? tool
const NAME_W = 18 // longest label ("Submission rules") plus two spaces

const clip = (s: string, n: number) => (s.length > n ? s.slice(0, Math.max(0, n - 1)) + '…' : s)
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

/** One status file's JSON as a Check, or null when it is not one (a partial write is retried next scan). */
export function toCheck(doc: any, fallbackTool: string, stamp: number | null): Check | null {
  if (!doc || typeof doc !== 'object' || !['ok', 'warn', 'fail'].includes(doc.status)) return null
  const t = Date.parse(doc.updated)
  const updated = Number.isFinite(t) ? t : null
  return {
    tool: String(doc.tool || fallbackTool),
    status: doc.status,
    summary: String(doc.summary ?? '').slice(0, 100),
    items: (Array.isArray(doc.items) ? doc.items : []).slice(0, 20)
      .map((i: any) => ({ where: String(i?.where ?? ''), message: String(i?.message ?? '') })),
    updated,
    // `stamp` is when the compile loop last saw the LaTeX sources change (epoch seconds)
    stale: updated !== null && stamp !== null && updated < stamp * 1000,
  }
}

/** The compile loop's build-state.json as a Check; null before its first build (only the start stamp). */
export function buildCheck(state: any, mtimeMs: number | null): Check | null {
  const problems = state?.problems
  if (!problems || typeof problems !== 'object') return null
  const items = Object.entries(problems).flatMap(([file, list]) =>
    Array.isArray(list) ? list.map(p => ({ where: file, message: String(p) })) : [])
  const blocks = Number(state.blocks) || 0
  return {
    tool: 'build',
    status: blocks > 0 ? 'fail' : items.length ? 'warn' : 'ok',
    summary: blocks > 0
      ? `broken after the last edit (${plural(blocks, 'fix attempt')})`
      : items.length ? `${plural(items.length, 'unresolved reference')} or citations` : `${plural(Object.keys(problems).length, 'document')} ${Object.keys(problems).length === 1 ? 'compiles' : 'compile'}`,
    items: items.slice(0, 20),
    // built_at (epoch s) is set only when a build ran; the file's mtime also moves at every SessionStart
    updated: typeof state.built_at === 'number' ? state.built_at * 1000 : mtimeMs,
    stale: false,
  }
}

/** One check per tool, the newest result winning (a paper in paper/ and the repo root can both hold results). */
export function newestPerTool(checks: Check[]): Check[] {
  const best = new Map<string, Check>()
  for (const c of checks) {
    const old = best.get(c.tool)
    if (!old || (c.updated ?? -1) > (old.updated ?? -1)) best.set(c.tool, c)
  }
  return [...best.values()]
}

export const sortChecks = (checks: Check[]) =>
  [...checks].sort((a, b) => RANK[a.status] - RANK[b.status] || label(a.tool).localeCompare(label(b.tool)))

export const missing = (checks: Check[]) => EXPECTED.filter(t => !checks.some(c => c.tool === t))

export function age(ms: number | null): string {
  if (ms === null) return '?'
  const m = Math.floor(ms / 60000)
  return m < 1 ? 'now' : m < 60 ? `${m}m` : m < 1440 ? `${Math.floor(m / 60)}h` : `${Math.floor(m / 1440)}d`
}

/** "⏺ AgenTeX · paper health", the ⏺ coloured by the worst result as Claude Code colours a finished tool call. */
export function headerRow(checks: Check[]): Row {
  const worst = sortChecks(checks)[0]?.status
  return [
    { text: '⏺ ', color: worst && COLOR[worst], dim: !worst },
    { text: 'Agen', color: BLUE, bold: true }, { text: 'TeX', bold: true }, { text: ' · paper health' },
  ]
}

/** "✗ 2  ! 1  ✓ 6  · 4": the counts beside the header, zeros left out; empty before anything ran. */
export function tally(checks: Check[]): Row {
  const parts: Row = (['fail', 'warn', 'ok'] as const).flatMap(s => {
    const n = checks.filter(c => c.status === s).length
    return n ? [{ text: `${GLYPH[s]} ${n}`, color: COLOR[s] }] : []
  })
  const notRun = missing(checks).length
  if (checks.length && notRun) parts.push({ text: `· ${notRun}`, dim: true })
  return parts.flatMap((p, i) => (i ? [{ text: '  ' }, p] : [p]))
}

/** The name column's width for these rows: the longest name shown plus two spaces, so short names leave the summary room. */
export const nameWidth = (checks: Check[]) => Math.max(0, ...checks.map(c => label(c.tool).length)) + 2

export type TreeRow = { key: string; row: Row; press?: string } // press: the tool whose items it opens, or PASSING

/**
 * The tree under the header: what needs attention, worst first; the passing checks folded into one row unless
 * `showPassing`; then one dim line naming what never ran. `opened` is the check whose file:line items show.
 */
export function treeRows(
  checks: Check[], now: number, cols: number,
  { opened = null, showPassing = false, hints = false }: { opened?: string | null; showPassing?: boolean; hints?: boolean } = {},
): TreeRow[] {
  const sorted = sortChecks(checks)
  const problems = sorted.filter(c => c.status !== 'ok')
  const passing = sorted.filter(c => c.status === 'ok')
  const notRun = missing(checks)
  const w = cols - BRANCH.length
  const nameW = nameWidth(showPassing ? sorted : problems)
  const out: TreeRow[] = []
  const add = (c: Check) => {
    out.push({ key: `row:${c.tool}`, row: checkRow(c, now, w, nameW), press: c.tool })
    if (opened === c.tool) out.push(...itemRows(c, w).map((row, i) => ({ key: `item:${c.tool}:${i}`, row })))
  }
  if (!checks.length) out.push({ key: 'empty', row: [{ text: 'Nothing checked yet. Run the quick checks to start.', dim: true }] })
  problems.forEach(add)
  if (passing.length) {
    const hint: Row = hints ? [{ text: showPassing ? '  ↵ to hide' : '  ↵ to show', dim: true }] : []
    out.push({ key: PASSING, press: PASSING, row: [{ text: '✓ ', color: COLOR.ok }, { text: `${passing.length} passing` }, ...hint] })
    if (showPassing) passing.forEach(add)
  }
  if (checks.length && notRun.length)
    out.push({ key: 'notrun', row: [{ text: clip(`· ${notRun.length} not run: ${notRun.map(label).join(', ')}`, w), dim: true }] })
  return out.map((r, i) => ({ ...r, row: [{ text: i ? INDENT : BRANCH, dim: true }, ...r.row] }))
}

/**
 * One check as a row sized to `cols`: glyph, name, summary, age. `nameW` pads the names into a column (see nameWidth),
 * which only a monospace surface lines up, so 0 means no column; without room for columns the parts run on with dots,
 * and the narrowest drop the summary.
 */
export function checkRow(c: Check, now: number, cols: number, nameW = NAME_W): Row {
  const when = age(c.updated === null ? null : now - c.updated) + (c.stale ? ' stale' : '')
  const name = label(c.tool)
  const room = cols - 2 - nameW - 2 - when.length
  const loose = cols - 2 - name.length - 3 - 3 - when.length
  const middle = nameW && room >= 12 ? name.padEnd(nameW) + clip(c.summary, room).padEnd(room) + '  '
    : loose >= 8 ? `${name} · ${clip(c.summary, loose)} · `
    : `${name} · ` // the dot keeps "Build · now" from reading as a command
  return [
    { text: `${GLYPH[c.status]} `, color: COLOR[c.status], bold: c.status !== 'ok' },
    { text: middle },
    { text: when, dim: true },
  ]
}

/** A check's items (file:line and message), shown under its row when the person opens it. */
export function itemRows(c: Check, cols: number): Row[] {
  if (!c.items.length) return [[{ text: '    no locations listed', dim: true }]]
  return c.items.map(i => [{ text: '    ' + clip(`${i.where}  ${i.message}`, Math.max(8, cols - 4)), dim: true }])
}

/** The whole view as plain text: what `/agentex` prints where no surface draws panes. */
export function plainText(checks: Check[], now: number, cols = 80): string {
  const str = (r: Row) => r.map(s => s.text).join('')
  const head = headerRow(checks)
  const right = tally(checks)
  const gap = cols - str(head).length - str(right).length
  const rows: Row[] = [
    gap >= 2 ? [...head, { text: ' '.repeat(gap) }, ...right] : head, // too narrow for the counts: the tree says them
    ...treeRows(checks, now, cols, { showPassing: true }).map(r => r.row),
    [],
    [{ text: '  /agentex:check runs the quick checks · /agentex:health says what to fix next' }],
  ]
  return rows.map(r => str(r).trimEnd()).join('\n')
}

/** The status line under the prompt, or undefined (cleared) while nothing needs attention. */
export function statusText(checks: Check[]): string | undefined {
  const fail = checks.filter(c => c.status === 'fail').length
  const warn = checks.filter(c => c.status === 'warn').length
  if (!fail && !warn) return undefined
  return `AgenTeX ${[fail && `✗ ${fail} failing`, warn && `! ${warn} to check`].filter(Boolean).join(' · ')} · /agentex`
}

/** Checks that are failing now and were not at the previous scan; none on the first scan of a session. */
export function flips(prev: Check[] | undefined, next: Check[]): Check[] {
  if (!prev) return []
  return next.filter(c => c.status === 'fail' && prev.find(p => p.tool === c.tool)?.status !== 'fail')
}

export function toastText(flipped: Check[]): string {
  return flipped.length === 1
    ? `✗ ${label(flipped[0]!.tool)} now failing: ${clip(flipped[0]!.summary, 80)} · /agentex`
    : `✗ ${flipped.map(c => label(c.tool)).join(', ')} now failing · /agentex`
}
