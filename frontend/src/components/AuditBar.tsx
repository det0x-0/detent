import { Download, Loader2 } from 'lucide-react'
import { useState, type ReactNode } from 'react'

import { useApi } from '../hooks/useApi'
import { useWorkspace } from '../hooks/useWorkspace'
import { when } from '../services/format'
import type { Audit } from '../types'
import { RunAudit } from './RunAudit'
import { Button, Empty, LevelTag, Loading, Note, PageHead, Panel, Problem, ReviewTag } from './ui'

/** The frame of the three pages that show one audit: which audit it is, its score, and its state. */
export function AuditPage({ title, text, children }: { title: string; text: string; children: (audit: Audit, reload: () => Promise<void>) => ReactNode }) {
  const { auditId, audits, project, projects, chooseAudit } = useWorkspace()
  const [asking, setAsking] = useState(false)
  const audit = useApi<Audit>(auditId ? `/audits/${auditId}` : null, 2000)
  const data = audit.data
  const rows = audits.filter((a) => a.project_id === (data?.project_id ?? project?.id))
  const running = data?.state === 'running'

  return (
    <>
      <PageHead
        title={title}
        text={text}
        side={
          <Button look="main" onClick={() => setAsking(true)} disabled={!project?.session || running}>
            Run audit
          </Button>
        }
      />
      {asking && project && <RunAudit project={project} onClose={() => setAsking(false)} />}
      {!auditId && projects && (
        <Panel>
          <Empty title="No audit yet">
            {project?.session ? 'Run an audit to check everything that changed since the baseline.' : 'Register a project and start monitoring first. An audit compares the project with its baseline.'}
          </Empty>
        </Panel>
      )}
      {auditId && !data && (audit.error ? <Problem>{audit.error}</Problem> : <Loading />)}
      {data && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3 rounded-lg border border-line bg-panel px-4 py-3">
            <select
              aria-label="Audit"
              className="field !w-auto max-w-full"
              value={data.id}
              onChange={(event) => {
                const next = audits.find((a) => a.id === Number(event.target.value))
                if (next) chooseAudit(next)
              }}
            >
              {rows.map((a) => (
                <option key={a.id} value={a.id}>
                  Audit {a.id}, {when(a.created_at)}
                </option>
              ))}
            </select>
            {data.risk && (
              <div className="flex items-center gap-2">
                <span className="text-2xl leading-none font-semibold tabular-nums">{data.risk.score}</span>
                <LevelTag level={data.risk.level} />
                <span className="text-soft">{data.risk.verdict}</span>
              </div>
            )}
            {running ? (
              <span className="flex items-center gap-2 text-accent" role="status">
                <Loader2 size={15} className="animate-spin" aria-hidden /> {data.stage}
              </span>
            ) : (
              data.state === 'done' && <ReviewTag status={data.review_status} />
            )}
            {data.state === 'done' && (
              <span className="ml-auto flex gap-1">
                {(['html', 'json'] as const).map((kind) => (
                  <a key={kind} href={`/api/audits/${data.id}/report.${kind}`} className="inline-flex min-h-8 items-center gap-1.5 rounded-md px-2 text-soft hover:bg-raised hover:text-ink">
                    <Download size={15} aria-hidden /> {kind.toUpperCase()}
                  </a>
                ))}
              </span>
            )}
          </div>
          {data.error && <Problem>{data.error}</Problem>}
          {data.stale && data.state === 'done' && data.is_latest_baseline && <Note>The project changed again after this audit. Run a new audit to check the newest state.</Note>}
          {children(data, audit.reload)}
        </div>
      )}
    </>
  )
}
