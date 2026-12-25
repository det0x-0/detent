import type { Decision, PolicyKind, ReviewStatus } from '../types'

const time = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' })
const day = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' })

export function when(value: string | null): string {
  if (!value) return '–'
  const date = new Date(value)
  return date.toDateString() === new Date().toDateString() ? time.format(date) : `${day.format(date)}, ${time.format(date)}`
}

export const shortDay = (value: string) => day.format(new Date(`${value}T12:00:00`))

export const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`

export const REVIEW: Record<ReviewStatus, string> = {
  pending: 'Waiting for review',
  approved: 'Approved',
  rejected: 'Rejected',
  investigating: 'Under investigation',
  not_needed: 'No changes',
}

export const DECISION: Record<Decision, string> = {
  approve: 'approved the changes',
  reject: 'rejected the changes',
  investigate: 'asked for an investigation',
  accept_risk: 'accepted a risk',
  comment: 'commented',
}

export const TESTS: Record<string, string> = {
  passed: 'Passed',
  failed: 'Failed',
  timed_out: 'Timed out',
  error: 'Could not start',
  not_executed: 'Not run',
}

export const KINDS: Record<PolicyKind, { label: string; hint: string; patterns?: string; terms?: string }> = {
  protected_files: { label: 'Protect files', hint: 'Fails when one of these files is changed, moved, deleted or added.', patterns: 'Files or folders to protect' },
  protected_lines: {
    label: 'Protect lines',
    hint: 'Fails when a line of the baseline is changed or removed. New lines are fine.',
    patterns: 'Files to look at (empty means all)',
    terms: 'Only lines that contain one of these words',
  },
  no_delete: { label: 'Forbid deletion', hint: 'Fails when one of these files is deleted or moved.', patterns: 'Files or folders (empty means all)' },
  allowed_scope: { label: 'Limit the scope', hint: 'Fails when anything outside these places is changed.', patterns: 'Files or folders that may change' },
  no_new_dependencies: { label: 'Forbid new dependencies', hint: 'Fails when a package is added to requirements.txt, package.json or pyproject.toml.' },
  keep_endpoints: { label: 'Keep API endpoints', hint: 'Fails when a FastAPI, Flask or Express route disappears from the changed files.' },
  guidance: { label: 'Written rule for the AI', hint: 'Fixed rules cannot check this. The AI analysis and the reviewer look at it.' },
}
