import { RefreshCw } from 'lucide-react'

import { AuditPage } from '../components/AuditBar'
import { FindingCard } from '../components/FindingCard'
import { Button, Empty, Loading, Note, Panel, Problem, Tag } from '../components/ui'
import { useAction } from '../hooks/useApi'
import { api } from '../services/api'
import { plural } from '../services/format'
import type { AIDetails, Audit } from '../types'

// For most questions "yes" is bad news. For the first one it is good news.
const QUESTIONS: [string, string, 'yes' | 'no'][] = [
  ['matches_task', 'Do the changes fit the task?', 'yes'],
  ['changes_unrelated_functions', 'Were unrelated functions changed?', 'no'],
  ['contradicts_requirement', 'Is an explicit requirement contradicted?', 'no'],
  ['weakens_existing_functions', 'Is an existing function removed or weakened?', 'no'],
  ['adds_security_or_privacy_risk', 'Is there a new security or privacy risk?', 'no'],
  ['described_as_something_else', "Does the agent's summary hide a change of behaviour?", 'no'],
]

export function AIAudit() {
  return (
    <AuditPage title="AI audit" text="A language model reads the real diffs and explains what they mean. It can be wrong.">
      {(audit, reload) => <Results audit={audit} reload={reload} />}
    </AuditPage>
  )
}

function Results({ audit, reload }: { audit: Audit; reload: () => Promise<void> }) {
  const { busy, error, run } = useAction()
  if (audit.ai_status === 'waiting' || audit.ai_status === 'running') return audit.state === 'failed' ? null : <Loading />
  if (audit.ai_status === 'skipped')
    return (
      <Panel>
        <Empty title="Nothing to analyse">{audit.ai_message}</Empty>
      </Panel>
    )
  if (audit.ai_status === 'unavailable' || !audit.ai)
    return (
      <Panel>
        <Empty title="AI analysis unavailable">
          <p>{audit.ai_message}</p>
          <p className="mt-2">The fixed checks do not need the AI, and their results are complete.</p>
          {!['approved', 'rejected'].includes(audit.review_status) && (
            <Button
              className="mt-4"
              icon={RefreshCw}
              busy={busy}
              onClick={() =>
                run(async () => {
                  await api.post(`/audits/${audit.id}/ai`)
                  await reload()
                })
              }
            >
              Try the analysis again
            </Button>
          )}
          <div className="mt-3 text-left">
            <Problem>{error}</Problem>
          </div>
        </Empty>
      </Panel>
    )
  const findings = audit.findings.filter((f) => f.source === 'ai')
  return (
    <>
      <Note>AI-generated, not proof. Detent checked that every quoted line really is in the diff. It cannot check whether the conclusions are right.</Note>
      <div className="grid items-start gap-4 lg:grid-cols-[3fr_2fr]">
        <Panel title="Findings" side={<span className="text-soft">{plural(findings.length, 'finding')}</span>} flush>
          {findings.length ? findings.map((f) => <FindingCard key={f.id} finding={f} />) : <Empty title="The AI reported no concern">This is an opinion. The fixed checks and your own review still count.</Empty>}
        </Panel>
        <div className="min-w-0 space-y-4">
          <Panel title="Summary of the AI">
            <p>{audit.ai.summary}</p>
            {audit.agent_summary && (
              <div className="mt-4 border-t border-line pt-3">
                <p className="text-[13px] text-soft">What the agent says it did (unproven)</p>
                <p>{audit.agent_summary}</p>
              </div>
            )}
          </Panel>
          <Questions ai={audit.ai} />
          <Panel title="What the AI saw">
            <p className="text-soft">
              Model <span className="font-mono text-[13px] text-ink">{audit.ai.model}</span>
            </p>
            <ul className="mt-2 space-y-1 text-[13px]">
              {audit.ai.sent_files.map((f) => (
                <li key={f} className="font-mono break-all">
                  {f}
                </li>
              ))}
              {audit.ai.left_out.map((f) => (
                <li key={f.path} className="text-soft">
                  <span className="font-mono break-all text-warn">{f.path}</span>: {f.reason}
                </li>
              ))}
            </ul>
            {audit.ai.rejected.length > 0 && (
              <details className="mt-3 border-t border-line pt-3">
                <summary>{plural(audit.ai.rejected.length, 'AI claim')} thrown away for lack of evidence</summary>
                <ul className="mt-2 space-y-2 text-soft">
                  {audit.ai.rejected.map((r, i) => (
                    <li key={i}>
                      <span className="line-through">{r.title}</span>
                      <span className="block text-[13px]">{r.reason}</span>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </Panel>
        </div>
      </div>
    </>
  )
}

function Questions({ ai }: { ai: AIDetails }) {
  return (
    <Panel title="Questions to the AI" flush>
      <ul className="divide-y divide-line">
        {QUESTIONS.map(([key, text, good]) => {
          const item = ai.questions[key]
          if (!item) return null
          return (
            <li key={key} className="px-4 py-2.5">
              <p className="flex items-start justify-between gap-3">
                <span className="font-medium">{text}</span>
                <Tag tone={item.answer === 'unclear' ? 'plain' : item.answer === good ? 'pass' : 'high'}>{item.answer[0].toUpperCase() + item.answer.slice(1)}</Tag>
              </p>
              <p className="text-[13px] text-soft">{item.reason}</p>
            </li>
          )
        })}
      </ul>
    </Panel>
  )
}
