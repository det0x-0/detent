import { useState } from 'react'

import { DiffView } from '../components/DiffView'
import { RunAudit } from '../components/RunAudit'
import { Button, Counts, Empty, Loading, PageHead, Panel, Problem, StatusTag, TypeMark } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { useWorkspace } from '../hooks/useWorkspace'
import { plural, when } from '../services/format'
import type { Change, Changes, Diff } from '../types'

const FILTERS = ['all', 'added', 'modified', 'deleted', 'renamed'] as const

export function ChangeExplorer() {
  const { project, projects } = useWorkspace()
  const { data, error } = useApi<Changes>(project ? `/projects/${project.id}/changes` : null, 2000)
  const [view, setView] = useState<'net' | 'history'>('net')
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('all')
  const [chosen, setChosen] = useState('')
  const [asking, setAsking] = useState(false)

  const key = (c: Change) => (view === 'net' ? c.path : String(c.id))
  const all = (view === 'net' ? data?.changes : data?.history) ?? []
  const rows = all.filter((c) => filter === 'all' || c.type === filter)
  const current = rows.find((c) => key(c) === chosen) ?? rows[0]
  // The version in the address makes the diff load again when the file changes once more.
  const address = current && project ? `/projects/${project.id}/diff?${view === 'net' ? `path=${encodeURIComponent(current.path)}&v=${current.detected_at}` : `change_id=${current.id}`}` : null
  const diff = useApi<Diff>(address)

  return (
    <>
      <PageHead
        title="Change explorer"
        text="The real content of every change, read from Git and from Detent's own snapshots."
        side={
          <Button look="main" onClick={() => setAsking(true)} disabled={!project?.session || project.last_audit?.state === 'running'}>
            Run audit
          </Button>
        }
      />
      {asking && project && <RunAudit project={project} onClose={() => setAsking(false)} />}
      {error && <Problem>{error}</Problem>}
      {!project && projects && (
        <Panel>
          <Empty title="No project chosen">Register a project in the project monitor first.</Empty>
        </Panel>
      )}
      {project && !data && !error && <Loading />}
      {data && (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2">
            <div className="flex rounded-md border border-line bg-panel p-0.5" role="group" aria-label="View">
              {(
                [
                  ['net', 'Since the baseline'],
                  ['history', 'Every event'],
                ] as const
              ).map(([id, label]) => (
                <button key={id} type="button" aria-pressed={view === id} onClick={() => setView(id)} className={`rounded px-3 py-1 ${view === id ? 'bg-raised font-medium' : 'text-soft hover:text-ink'}`}>
                  {label}
                </button>
              ))}
            </div>
            <select aria-label="Type of change" className="field !w-auto" value={filter} onChange={(e) => setFilter(e.target.value as typeof filter)}>
              {FILTERS.map((f) => (
                <option key={f} value={f}>
                  {f === 'all' ? 'All types' : f[0].toUpperCase() + f.slice(1)}
                </option>
              ))}
            </select>
            <span className="text-soft">
              {plural(rows.length, view === 'net' ? 'file' : 'event')}
              {data.baseline && `. Baseline: ${data.baseline.origin}, ${when(data.baseline.started_at)}`}
            </span>
          </div>
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(300px,2fr)_5fr]">
            <Panel flush>
              {rows.length ? (
                <ul className="max-h-[72vh] divide-y divide-line overflow-y-auto">
                  {rows.map((c) => (
                    <li key={key(c)}>
                      <button type="button" aria-pressed={c === current} onClick={() => setChosen(key(c))} className={`flex w-full gap-2 px-3 py-2.5 text-left ${c === current ? 'bg-raised' : 'hover:bg-raised/50'}`}>
                        <TypeMark type={c.type} />
                        <span className="min-w-0 flex-1">
                          <span className="block font-mono text-[13px] break-all">{c.path}</span>
                          {c.old_path && <span className="block font-mono text-xs break-all text-soft">before: {c.old_path}</span>}
                          <span className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-soft">
                            <Counts additions={c.additions} deletions={c.deletions} />
                            <time className="tabular-nums">{when(c.detected_at)}</time>
                            {view === 'net' && <StatusTag status={c.status} />}
                          </span>
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty title={all.length ? 'No change of this type' : 'No changes'}>{!all.length && (data.baseline ? 'The folder is the same as its baseline.' : 'Start monitoring in the project monitor first.')}</Empty>
              )}
            </Panel>
            {current && (
              <Panel
                flush
                title={<span className="font-mono text-[13px] font-medium break-all">{current.path}</span>}
                side={diff.data && diff.data.source !== 'none' && <span className="text-[13px] text-soft">{diff.data.source === 'git' ? 'Diff from Git' : 'Diff from snapshots'}</span>}
              >
                {diff.error ? (
                  <div className="p-4">
                    <Problem>{diff.error}</Problem>
                  </div>
                ) : diff.data ? (
                  <DiffView diff={diff.data} />
                ) : (
                  <Loading />
                )}
              </Panel>
            )}
          </div>
        </>
      )}
    </>
  )
}
