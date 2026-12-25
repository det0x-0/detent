import { ChevronRight } from 'lucide-react'

import { AuditPage } from '../components/AuditBar'
import { EvidenceList, Loading, Panel, StatusTag, Tag } from '../components/ui'
import { plural, TESTS } from '../services/format'
import type { Audit, Check, CheckStatus } from '../types'

const RANK: Record<CheckStatus, number> = { FAIL: 0, WARNING: 1, PASS: 2, SKIPPED: 3 }

export function VerificationCenter() {
  return (
    <AuditPage title="Verification center" text="Fixed rules, no AI. The same changes always give the same result.">
      {(audit) => (audit.checks.length ? <Results audit={audit} /> : audit.state === 'running' ? <Loading /> : null)}
    </AuditPage>
  )
}

function Results({ audit }: { audit: Audit }) {
  const count = (status: CheckStatus) => audit.checks.filter((c) => c.status === status).length
  const overall = (['FAIL', 'WARNING', 'PASS'] as const).find((s) => count(s)) ?? 'SKIPPED'
  const tests = audit.tests
  return (
    <>
      <Panel
        title={
          <span className="flex items-center gap-2">
            Overall <StatusTag status={overall} />
          </span>
        }
        side={
          <span className="text-soft tabular-nums">
            {count('FAIL')} failed, {plural(count('WARNING'), 'warning')}, {count('PASS')} passed, {count('SKIPPED')} not run
          </span>
        }
        flush
      >
        <ul className="divide-y divide-line">
          {[...audit.checks]
            .sort((a, b) => RANK[a.status] - RANK[b.status])
            .map((check) => (
              <Row key={check.id} check={check} />
            ))}
        </ul>
      </Panel>
      {tests && (
        <Panel
          title={
            <span className="flex items-center gap-2">
              Test run <Tag tone={tests.status === 'passed' ? 'pass' : tests.status === 'not_executed' ? 'plain' : 'fail'}>{TESTS[tests.status]}</Tag>
            </span>
          }
          side={tests.command && <span className="text-soft tabular-nums">Exit code {tests.exit_code ?? 'none'}, {tests.seconds} s</span>}
        >
          <p className="text-soft">{tests.message}</p>
          {tests.command && (
            <pre className="mt-2 max-h-80 overflow-auto rounded-md border border-line bg-ground p-3 font-mono text-xs leading-5">
              <span className="text-faint">$ {tests.command}</span>
              {`\n${(tests.stdout + tests.stderr).trim()}`}
            </pre>
          )}
        </Panel>
      )}
    </>
  )
}

function Row({ check }: { check: Check }) {
  const head = (
    <span className="grid flex-1 gap-x-4 gap-y-1 sm:grid-cols-[104px_180px_1fr]">
      <span>
        <StatusTag status={check.status} />
      </span>
      <span className="font-medium">{check.name}</span>
      <span className="text-soft">
        {check.policy && <span className="block text-ink">{check.policy}</span>}
        {check.explanation}
      </span>
    </span>
  )
  if (!check.evidence.length) return <li className="flex gap-2 py-3 pr-4 pl-10">{head}</li>
  return (
    <li>
      <details open={check.status === 'FAIL'} className="group">
        <summary className="flex list-none gap-2 px-4 py-3 hover:bg-raised/50">
          <ChevronRight size={16} className="mt-0.5 shrink-0 text-faint transition-transform group-open:rotate-90" aria-hidden />
          {head}
        </summary>
        <div className="px-4 pb-4 sm:pl-10">
          <EvidenceList items={check.evidence} />
        </div>
      </details>
    </li>
  )
}
