import { useState } from 'react'

import { AuditPage } from '../components/AuditBar'
import { FindingCard } from '../components/FindingCard'
import { Button, Counts, Empty, LevelTag, Loading, Panel, Problem, StatusTag, TypeMark } from '../components/ui'
import { useAction } from '../hooks/useApi'
import { useWorkspace } from '../hooks/useWorkspace'
import { api } from '../services/api'
import { DECISION, plural, REVIEW, when } from '../services/format'
import type { Audit, Change, Decision } from '../types'

export function ReviewCenter() {
  const { audits, auditId, chooseAudit } = useWorkspace()
  const waiting = audits.filter((a) => a.state === 'done' && ['pending', 'investigating'].includes(a.review_status))
  return (
    <AuditPage title="Review center" text="You decide. Detent records the decision and never changes, reverts or commits your code.">
      {(audit, reload) => (
        <>
          {waiting.length > 1 && (
            <nav aria-label="Pending reviews" className="flex gap-2 overflow-x-auto pb-1">
              {waiting.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  aria-pressed={a.id === auditId}
                  onClick={() => chooseAudit(a)}
                  className={`flex shrink-0 items-center gap-2 rounded-md border px-3 py-1.5 ${a.id === auditId ? 'border-accent bg-raised' : 'border-line bg-panel hover:border-faint'}`}
                >
                  <span className="font-semibold tabular-nums">{a.risk?.score}</span> Audit {a.id}, {a.project_name}
                </button>
              ))}
            </nav>
          )}
          {audit.state === 'running' ? <Loading /> : audit.state === 'done' && <Sheet key={audit.id} audit={audit} reload={reload} />}
        </>
      )}
    </AuditPage>
  )
}

function Sheet({ audit, reload }: { audit: Audit; reload: () => Promise<void> }) {
  const [picked, setPicked] = useState<number[]>([])
  const toggle = (id: number) => setPicked((old) => (old.includes(id) ? old.filter((x) => x !== id) : [...old, id]))
  if (audit.review_status === 'not_needed')
    return (
      <Panel>
        <Empty title="Nothing to decide">This audit found no change since the baseline.</Empty>
      </Panel>
    )
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[3fr_2fr]">
      <div className="min-w-0 space-y-4">
        <Panel title="Findings" side={<span className="text-soft">{plural(audit.findings.length, 'finding')}</span>} flush>
          {audit.findings.length ? (
            audit.findings.map((f) => (
              <FindingCard
                key={f.id}
                finding={f}
                select={!f.accepted && <input type="checkbox" className="size-4 accent-[#58c4c9]" checked={picked.includes(f.id)} onChange={() => toggle(f.id)} aria-label={`Select finding: ${f.title}`} />}
              />
            ))
          ) : (
            <Empty title="No finding">No check failed, and the AI reported no concern.</Empty>
          )}
        </Panel>
        <Panel title="Changed files" flush>
          <ul className="divide-y divide-line">
            {audit.files.map((f) => (
              <li key={f.path} className="flex flex-wrap items-center gap-3 px-4 py-2">
                <TypeMark type={f.type as Change['type']} />
                <span className="min-w-0 flex-1 font-mono text-[13px] break-all">{f.path}</span>
                <Counts additions={f.additions} deletions={f.deletions} />
                <StatusTag status={f.status} />
              </li>
            ))}
          </ul>
        </Panel>
      </div>
      <div className="min-w-0 space-y-4 lg:sticky lg:top-6">
        <Decide audit={audit} picked={picked} done={() => setPicked([])} reload={reload} />
        {audit.risk && (
          <Panel title="How the score was calculated" side={<span className="text-lg font-semibold tabular-nums">{audit.risk.score}</span>}>
            {audit.risk.parts.length ? (
              <table className="w-full">
                <tbody>
                  {audit.risk.parts.map((p, i) => (
                    <tr key={i} className="align-top">
                      <td className="w-10 py-1.5 pr-3 text-right font-semibold tabular-nums">{p.points}</td>
                      <td className="py-1.5">
                        <span className={p.accepted ? 'text-faint line-through' : ''}>{p.label}</span>
                        <span className="block text-[13px] text-soft">
                          {p.reason}
                          {p.accepted && ', accepted risk'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-soft">Nothing added points. The tests passed, and the AI analysis ran.</p>
            )}
            {audit.risk.open_score !== audit.risk.score && (
              <p className="mt-3 flex items-center gap-2 border-t border-line pt-3">
                Without accepted risks: <b className="tabular-nums">{audit.risk.open_score}</b> <LevelTag level={audit.risk.open_level} />
              </p>
            )}
            <p className="mt-3 text-[13px] text-soft">Fixed rules, 100 at most. The AI cannot set the score. The points are in backend/risk_rules.json.</p>
          </Panel>
        )}
        <Panel title="Decisions so far" flush>
          {audit.reviews.length ? (
            <ol className="divide-y divide-line">
              {audit.reviews.map((r) => (
                <li key={r.id} className="px-4 py-2.5">
                  <p>
                    <b className="font-medium">{r.reviewer}</b> {DECISION[r.decision]}
                  </p>
                  {r.comment && <p className="text-soft">“{r.comment}”</p>}
                  <p className="text-[13px] text-soft">
                    {when(r.created_at)}
                    {r.previous_status !== r.new_status && `, ${REVIEW[r.previous_status].toLowerCase()} to ${REVIEW[r.new_status].toLowerCase()}`}
                    {r.findings.length > 0 && `, ${plural(r.findings.length, 'finding')} reviewed`}
                  </p>
                </li>
              ))}
            </ol>
          ) : (
            <p className="px-4 py-6 text-center text-soft">No decision yet.</p>
          )}
        </Panel>
      </div>
    </div>
  )
}

function Decide({ audit, picked, done, reload }: { audit: Audit; picked: number[]; done: () => void; reload: () => Promise<void> }) {
  const { reload: reloadAll } = useWorkspace()
  const { busy, error, run } = useAction()
  const [reviewer, setReviewer] = useState(() => localStorage.getItem('detent.reviewer') ?? '')
  const [comment, setComment] = useState('')
  const [baseline, setBaseline] = useState(true)
  const canMove = audit.is_latest_baseline && !audit.project.removed_at

  const decide = (decision: Decision) =>
    run(async () => {
      localStorage.setItem('detent.reviewer', reviewer)
      try {
        await api.post(`/audits/${audit.id}/review`, {
          decision,
          comment,
          reviewer: reviewer.trim() || 'Reviewer',
          finding_ids: decision === 'accept_risk' ? picked : [],
          new_baseline: decision === 'approve' && baseline && canMove,
        })
        setComment('')
        done()
      } finally {
        await Promise.all([reload(), reloadAll()])
      }
    })

  return (
    <Panel title="Your decision">
      <div className="space-y-3">
        <input className="field" aria-label="Your name" placeholder="Your name" value={reviewer} onChange={(e) => setReviewer(e.target.value)} maxLength={120} />
        <textarea className="field min-h-20" aria-label="Comment" placeholder="Comment or reason" value={comment} onChange={(e) => setComment(e.target.value)} />
        {canMove && (
          <label className="flex gap-2 text-soft">
            <input type="checkbox" className="mt-1 size-4 shrink-0 accent-[#58c4c9]" checked={baseline} onChange={(e) => setBaseline(e.target.checked)} />
            When I approve, use the audited state as the new baseline
          </label>
        )}
        <div className="grid grid-cols-2 gap-2">
          <Button look="main" busy={busy} onClick={() => decide('approve')}>
            Approve changes
          </Button>
          <Button look="danger" busy={busy} onClick={() => decide('reject')}>
            Reject changes
          </Button>
          <Button busy={busy} onClick={() => decide('investigate')}>
            Investigate further
          </Button>
          <Button busy={busy} disabled={!comment.trim()} onClick={() => decide('comment')}>
            Add comment only
          </Button>
        </div>
        {audit.findings.some((f) => !f.accepted) && (
          <div className="border-t border-line pt-3">
            <Button className="w-full" busy={busy} disabled={!picked.length || !comment.trim()} onClick={() => decide('accept_risk')}>
              Accept risk of {plural(picked.length, 'selected finding')}
            </Button>
            <p className="mt-1.5 text-[13px] text-soft">Select findings on the page and write the reason as a comment.</p>
          </div>
        )}
        <Problem>{error}</Problem>
      </div>
    </Panel>
  )
}
