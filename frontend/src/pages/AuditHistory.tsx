import { Download } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { Empty, LevelTag, PageHead, Panel, ReviewTag, Tag } from '../components/ui'
import { useWorkspace } from '../hooks/useWorkspace'
import { plural, TESTS, when } from '../services/format'

const AI: Record<string, string> = { done: 'Done', unavailable: 'Unavailable', skipped: 'Not needed', running: 'Running', waiting: 'Waiting' }

export function AuditHistory() {
  const { audits, chooseAudit } = useWorkspace()
  const [project, setProject] = useState(0)
  const navigate = useNavigate()
  const names = [...new Map(audits.map((a) => [a.project_id, a.project_name]))]
  const rows = audits.filter((a) => !project || a.project_id === project)
  return (
    <>
      <PageHead
        title="Audit history"
        text="Every audit stays here, also after a project was removed."
        side={
          names.length > 1 && (
            <select aria-label="Project" className="field !w-auto" value={project} onChange={(e) => setProject(Number(e.target.value))}>
              <option value={0}>All projects</option>
              {names.map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          )
        }
      />
      <Panel flush>
        {rows.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left whitespace-nowrap">
              <thead className="text-[13px] text-soft">
                <tr className="border-b border-line">
                  {['Audit', 'Started', 'Files', 'Checks', 'Tests', 'AI', 'Risk', 'Decision', 'Report'].map((h) => (
                    <th key={h} className="px-4 py-2 font-medium">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((a) => (
                  <tr key={a.id} className="hover:bg-raised/50">
                    <td className="px-4 py-2.5">
                      <button
                        type="button"
                        className="text-left"
                        onClick={() => {
                          chooseAudit(a)
                          navigate('/review')
                        }}
                      >
                        <span className="font-medium text-accent hover:underline">Audit {a.id}</span>
                        <span className="block text-[13px] text-soft">{a.project_name}</span>
                      </button>
                    </td>
                    <td className="px-4 py-2.5 text-soft tabular-nums">{when(a.created_at)}</td>
                    <td className="px-4 py-2.5 tabular-nums">{a.changed_files}</td>
                    <td className="px-4 py-2.5 tabular-nums">
                      {a.state === 'done' ? (
                        <>
                          <span className={a.failed ? 'text-fail' : ''}>{a.failed} failed</span>
                          <span className="text-soft">, {plural(a.warnings, 'warning')}</span>
                        </>
                      ) : (
                        '–'
                      )}
                    </td>
                    <td className="px-4 py-2.5">{a.tests ? TESTS[a.tests] : '–'}</td>
                    <td className="px-4 py-2.5">{AI[a.ai_status]}</td>
                    <td className="px-4 py-2.5">
                      {a.risk ? (
                        <span className="flex items-center gap-2">
                          <b className="w-6 text-right tabular-nums">{a.risk.score}</b> <LevelTag level={a.risk.level} />
                        </span>
                      ) : (
                        '–'
                      )}
                    </td>
                    <td className="px-4 py-2.5">{a.state === 'done' ? <ReviewTag status={a.review_status} /> : <Tag tone={a.state === 'failed' ? 'fail' : 'plain'}>{a.state === 'failed' ? 'Audit failed' : 'Running'}</Tag>}</td>
                    <td className="px-4 py-2.5">
                      {a.state === 'done' && (
                        <span className="flex gap-3">
                          {(['html', 'json'] as const).map((kind) => (
                            <a key={kind} href={`/api/audits/${a.id}/report.${kind}`} aria-label={`Download audit ${a.id} as ${kind.toUpperCase()}`} className="inline-flex items-center gap-1 text-soft hover:text-ink">
                              <Download size={14} aria-hidden /> {kind.toUpperCase()}
                            </a>
                          ))}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No audit yet">Finished audits appear here with their score, their decision and their reports.</Empty>
        )}
      </Panel>
    </>
  )
}
