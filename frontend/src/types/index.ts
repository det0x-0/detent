export type CheckStatus = 'PASS' | 'WARNING' | 'FAIL' | 'SKIPPED'
export type Severity = 'critical' | 'high' | 'medium' | 'low'
export type RiskLevel = Severity | 'clear'
export type ReviewStatus = 'pending' | 'approved' | 'rejected' | 'investigating' | 'not_needed'
export type Decision = 'approve' | 'reject' | 'investigate' | 'accept_risk' | 'comment'

export interface Session {
  id: number
  started_at: string
  stopped_at: string | null
  origin: string
  git_commit: string | null
  git_branch: string | null
  files: number
  unreadable: string[]
}

export interface RiskPart {
  finding_id: number | null
  label: string
  reason: string
  points: number
  accepted: boolean
}

export interface Risk {
  score: number
  level: RiskLevel
  open_score: number
  open_level: RiskLevel
  verdict: string
  parts: RiskPart[]
}

export interface AuditRow {
  id: number
  project_id: number
  project_name: string
  created_at: string
  finished_at: string | null
  state: 'running' | 'done' | 'failed'
  stage: string
  error: string
  review_status: ReviewStatus
  ai_status: string
  risk: Risk | null
  changed_files: number
  failed: number
  warnings: number
  passed: number
  ai_findings: number
  tests: string | null
}

export interface Project {
  id: number
  name: string
  path: string
  description: string
  task: string
  test_command: string
  test_timeout: number
  ignored: string[]
  monitoring: boolean
  problem: string
  created_at: string
  last_scan_at: string | null
  session: Session | null
  git: string
  changed_files: number
  policies: number
  last_audit: AuditRow | null
}

export type PolicyKind =
  | 'protected_files'
  | 'protected_lines'
  | 'no_delete'
  | 'allowed_scope'
  | 'no_new_dependencies'
  | 'keep_endpoints'
  | 'guidance'

export interface PolicyInput {
  text: string
  kind: PolicyKind
  patterns: string[]
  terms: string[]
  severity: Severity
  enabled: boolean
}

export interface Policy extends PolicyInput {
  id: number
}

export interface Change {
  id: number | null
  path: string
  old_path: string | null
  type: 'added' | 'modified' | 'deleted' | 'renamed'
  additions: number | null
  deletions: number | null
  detected_at: string | null
  status: CheckStatus | 'not_verified'
  audit_id: number | null
  note: string
}

export interface Changes {
  baseline: Session | null
  changes: Change[]
  history: Change[]
}

export interface Diff {
  path: string
  old_path: string | null
  type: string
  diff: string
  source: 'git' | 'snapshot' | 'none'
  note: string
  additions: number | null
  deletions: number | null
}

export interface Evidence {
  path: string
  line: number | null
  text: string
}

export interface Check {
  id: number
  key: string
  name: string
  status: CheckStatus
  severity: Severity | null
  policy: string | null
  explanation: string
  evidence: Evidence[]
  files: string[]
}

export interface Finding {
  id: number
  source: 'deterministic' | 'ai'
  title: string
  severity: Severity
  files: string[]
  lines: Evidence[]
  explanation: string
  evidence: Evidence[]
  policy: string | null
  action: string
  confidence: string | null
  accepted: boolean
}

export interface TestRun {
  id: number
  created_at: string
  command: string
  status: 'passed' | 'failed' | 'timed_out' | 'error' | 'not_executed'
  exit_code: number | null
  seconds: number
  stdout: string
  stderr: string
  message: string
}

export interface Review {
  id: number
  created_at: string
  reviewer: string
  decision: Decision
  comment: string
  findings: { id: number; title: string }[]
  previous_status: ReviewStatus
  new_status: ReviewStatus
}

export interface AIDetails {
  model: string
  summary: string
  questions: Record<string, { answer: 'yes' | 'no' | 'unclear'; reason: string }>
  sent_files: string[]
  left_out: { path: string; reason: string }[]
  rejected: { title: string; reason: string }[]
}

export interface Audit {
  id: number
  project_id: number
  project: { id: number; name: string; path: string; removed_at: string | null }
  created_at: string
  finished_at: string | null
  state: 'running' | 'done' | 'failed'
  stage: string
  error: string
  task: string
  agent_summary: string
  policies: Policy[]
  baseline_label: string
  review_status: ReviewStatus
  ai_status: 'waiting' | 'running' | 'done' | 'unavailable' | 'skipped'
  ai_message: string
  ai: AIDetails | null
  risk: Risk | null
  stale: boolean
  is_latest_baseline: boolean
  files_monitored: number
  files: (Diff & { status: CheckStatus })[]
  checks: Check[]
  findings: Finding[]
  tests: TestRun | null
  reviews: Review[]
}

export interface Stats {
  projects: number
  active_sessions: number
  files_monitored: number
  total_changes: number
  failed_checks: number
  pending_reviews: number
  audits: number
  risk: Record<RiskLevel, number>
  changes_per_day: { day: string; changes: number }[]
  activity: { at: string; kind: 'change' | 'audit' | 'review'; project: string; text: string; audit_id: number | null; detail: string }[]
}

export interface Health {
  version: string
  git: boolean
  demo_path: string | null
  ai: { ready: boolean; code: string; message: string; model: string; base_url: string }
  risk_rules: Record<string, unknown>
}
