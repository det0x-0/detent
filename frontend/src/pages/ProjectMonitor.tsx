import { FlaskConical, Pencil, Play, Plus, RotateCcw, Square, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { PolicyForm } from '../components/PolicyForm'
import { ProjectForm } from '../components/ProjectForm'
import { RunAudit } from '../components/RunAudit'
import { Button, Counts, Empty, Loading, Modal, Note, PageHead, Panel, Problem, Tag, TypeMark } from '../components/ui'
import { useAction, useApi } from '../hooks/useApi'
import { useWorkspace } from '../hooks/useWorkspace'
import { api } from '../services/api'
import { KINDS, plural, TESTS, when } from '../services/format'
import type { Changes, Policy, Project, TestRun } from '../types'

export function ProjectMonitor() {
  const { projects, project, chooseProject } = useWorkspace()
  const [adding, setAdding] = useState(false)
  if (!projects) return <Loading />
  return (
    <>
      <PageHead
        title="Project monitor"
        text="Detent watches these folders in the background, also while this page is closed."
        side={
          <Button look={projects.length ? 'normal' : 'main'} icon={Plus} onClick={() => setAdding(true)}>
            Register project
          </Button>
        }
      />
      {adding && <ProjectForm onClose={() => setAdding(false)} />}
      {projects.length === 0 ? (
        <Panel>
          <Empty title="No project yet">Register the folder in which a coding agent works. Detent only reads it and never changes your code.</Empty>
        </Panel>
      ) : (
        <div className="space-y-4">
          <div className="overflow-x-auto rounded-lg border border-line bg-panel">
            <table className="w-full text-left">
              <thead className="text-[13px] text-soft">
                <tr className="border-b border-line">
                  {['Project', 'Status', 'Files', 'Changed', 'Last comparison'].map((h) => (
                    <th key={h} className="px-4 py-2 font-medium">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {projects.map((p) => (
                  <tr key={p.id} className={p.id === project?.id ? 'bg-raised' : 'hover:bg-raised/50'}>
                    <td className="px-4 py-2.5">
                      <button type="button" className="text-left" aria-pressed={p.id === project?.id} onClick={() => chooseProject(p.id)}>
                        <span className="font-medium">{p.name}</span>
                        <span className="block font-mono text-xs break-all text-soft">{p.path}</span>
                      </button>
                    </td>
                    <td className="px-4 py-2.5">{p.problem ? <Tag tone="fail">Problem</Tag> : p.monitoring ? <Tag tone="pass">Monitoring</Tag> : <Tag tone="plain">Stopped</Tag>}</td>
                    <td className="px-4 py-2.5 tabular-nums">{p.session?.files ?? '–'}</td>
                    <td className="px-4 py-2.5 tabular-nums">{p.changed_files}</td>
                    <td className="px-4 py-2.5 whitespace-nowrap text-soft tabular-nums">{when(p.last_scan_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {project && <Details key={project.id} project={project} />}
        </div>
      )}
    </>
  )
}

function Details({ project }: { project: Project }) {
  const { reload, health } = useWorkspace()
  const { busy, error, run } = useAction()
  const policies = useApi<Policy[]>(`/projects/${project.id}/policies`)
  const changes = useApi<Changes>(`/projects/${project.id}/changes`, 2000)
  const [open, setOpen] = useState<'edit' | 'audit' | 'baseline' | 'remove' | 'policy' | null>(null)
  const [editing, setEditing] = useState<Policy>()
  const [tests, setTests] = useState<TestRun>()
  const testing = useAction()
  const url = `/projects/${project.id}`
  const act = (action: () => Promise<unknown>) =>
    run(async () => {
      await action()
      await Promise.all([reload(), changes.reload()])
      setOpen(null)
    })

  return (
    <>
      {open === 'edit' && <ProjectForm project={project} onClose={() => setOpen(null)} />}
      {open === 'audit' && <RunAudit project={project} onClose={() => setOpen(null)} />}
      {open === 'policy' && <PolicyForm projectId={project.id} policy={editing} demo={project.path === health?.demo_path} onClose={() => setOpen(null)} onSaved={policies.reload} />}
      {open === 'baseline' && (
        <Modal title="Set a new baseline?" onClose={() => setOpen(null)}>
          <p>Detent will treat the current state of the folder as correct. {plural(project.changed_files, 'changed file')} will no longer appear as a difference. The history and all audits stay.</p>
          <div className="mt-5 flex justify-end gap-2">
            <Button look="quiet" onClick={() => setOpen(null)}>
              Cancel
            </Button>
            <Button look="main" busy={busy} onClick={() => act(() => api.post(`${url}/monitor/start`, { new_baseline: true }))}>
              Set new baseline
            </Button>
          </div>
        </Modal>
      )}
      {open === 'remove' && (
        <Modal title={`Remove ${project.name}?`} onClose={() => setOpen(null)}>
          <p>Detent stops watching this folder. Your files stay as they are, and earlier audits stay in the history.</p>
          <div className="mt-5 flex justify-end gap-2">
            <Button look="quiet" onClick={() => setOpen(null)}>
              Cancel
            </Button>
            <Button look="danger" busy={busy} onClick={() => act(() => api.remove(url))}>
              Remove project
            </Button>
          </div>
        </Modal>
      )}
      {project.problem && <Problem>{project.problem} Detent keeps trying.</Problem>}
      <Problem>{error}</Problem>

      <div className="grid items-start gap-4 lg:grid-cols-[3fr_2fr]">
        <div className="min-w-0 space-y-4">
          <Panel
            title={project.name}
            side={
              <div className="flex flex-wrap gap-2">
                {project.monitoring ? (
                  <Button icon={Square} busy={busy} onClick={() => act(() => api.post(`${url}/monitor/stop`))}>
                    Stop monitoring
                  </Button>
                ) : (
                  <Button look={project.session ? 'normal' : 'main'} icon={Play} busy={busy} onClick={() => act(() => api.post(`${url}/monitor/start`))}>
                    Start monitoring
                  </Button>
                )}
                {project.session && (
                  <Button look="main" onClick={() => setOpen('audit')} disabled={project.last_audit?.state === 'running'}>
                    Run audit
                  </Button>
                )}
              </div>
            }
          >
            <h3 className="text-[13px] text-soft">Task given to the coding agent</h3>
            <p className="max-w-[75ch] whitespace-pre-wrap">{project.task || 'Not entered yet. Without a task, nobody can judge whether the changes fit.'}</p>
            <dl className="mt-4 grid gap-x-5 gap-y-1.5 sm:grid-cols-[max-content_1fr]">
              {project.description && (
                <>
                  <dt className="text-soft">Description</dt>
                  <dd>{project.description}</dd>
                </>
              )}
              <dt className="text-soft">Baseline</dt>
              <dd>{project.session ? `${project.session.origin}, ${when(project.session.started_at)}` : 'Recorded when monitoring starts'}</dd>
              <dt className="text-soft">Git</dt>
              <dd className={project.session?.git_commit ? 'font-mono text-[13px]' : ''}>{project.git}</dd>
              <dt className="text-soft">Test command</dt>
              <dd className="flex flex-wrap items-center gap-2">
                {project.test_command ? <code className="font-mono text-[13px]">{project.test_command}</code> : 'Not set'}
                {project.test_command && (
                  <Button icon={FlaskConical} busy={testing.busy} className="text-[13px]" onClick={() => testing.run(async () => setTests(await api.post<TestRun>(`${url}/tests/run`)))}>
                    Run now
                  </Button>
                )}
              </dd>
            </dl>
            {tests && (
              <div className="mt-3">
                <p>
                  <Tag tone={tests.status === 'passed' ? 'pass' : 'fail'}>{TESTS[tests.status]}</Tag> <span className="text-soft">{tests.message}</span>
                </p>
                <pre className="mt-2 max-h-60 overflow-auto rounded-md border border-line bg-ground p-3 font-mono text-xs">{(tests.stdout + tests.stderr).trim() || 'No output'}</pre>
              </div>
            )}
            <Problem>{testing.error}</Problem>
            {!!project.session?.unreadable.length && (
              <div className="mt-3">
                <Note>Detent cannot read: {project.session.unreadable.join(', ')}</Note>
              </div>
            )}
            <div className="mt-4 flex flex-wrap gap-1 border-t border-line pt-3">
              <Button look="quiet" icon={Pencil} onClick={() => setOpen('edit')}>
                Edit
              </Button>
              {project.session && (
                <Button look="quiet" icon={RotateCcw} onClick={() => setOpen('baseline')}>
                  Set new baseline
                </Button>
              )}
              <Button look="quiet" icon={Trash2} onClick={() => setOpen('remove')}>
                Remove
              </Button>
            </div>
          </Panel>
          <Panel title="Recent file changes" flush side={<Link className="text-accent hover:underline" to="/changes">Open change explorer</Link>}>
            {changes.data?.history.length ? (
              <ul className="divide-y divide-line">
                {changes.data.history.slice(0, 8).map((c) => (
                  <li key={c.id} className="flex items-center gap-3 px-4 py-2">
                    <TypeMark type={c.type} />
                    <span className="min-w-0 flex-1 font-mono text-[13px] break-all">{c.path}</span>
                    <Counts additions={c.additions} deletions={c.deletions} />
                    <time className="hidden text-soft tabular-nums sm:block">{when(c.detected_at)}</time>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-4 py-8 text-center text-soft">{project.monitoring ? 'No change since the baseline. Detent is watching.' : 'Start monitoring to see changes.'}</p>
            )}
          </Panel>
        </div>
        <Panel
          title="Policies"
          flush
          side={
            <Button
              icon={Plus}
              onClick={() => {
                setEditing(undefined)
                setOpen('policy')
              }}
            >
              Add policy
            </Button>
          }
        >
          {policies.data?.length ? (
            <ul className="divide-y divide-line">
              {policies.data.map((policy) => (
                <li key={policy.id} className="px-4 py-3">
                  <p className={policy.enabled ? '' : 'text-faint line-through'}>{policy.text}</p>
                  <p className="mt-0.5 text-[13px] text-soft">
                    {KINDS[policy.kind].label}, {policy.severity}
                  </p>
                  {[...policy.patterns, ...policy.terms].length > 0 && <p className="font-mono text-xs break-all text-soft">{[...policy.patterns, ...policy.terms].join('  ')}</p>}
                  <div className="mt-1.5 -ml-3 flex flex-wrap">
                    <Button
                      look="quiet"
                      className="text-[13px]"
                      onClick={() => {
                        setEditing(policy)
                        setOpen('policy')
                      }}
                    >
                      Edit
                    </Button>
                    <Button
                      look="quiet"
                      className="text-[13px]"
                      onClick={() =>
                        run(async () => {
                          await api.patch(`${url}/policies/${policy.id}`, { enabled: !policy.enabled })
                          await policies.reload()
                        })
                      }
                    >
                      {policy.enabled ? 'Disable' : 'Enable'}
                    </Button>
                    <Button
                      look="quiet"
                      className="text-[13px]"
                      onClick={() =>
                        run(async () => {
                          await api.remove(`${url}/policies/${policy.id}`)
                          await policies.reload()
                        })
                      }
                    >
                      Delete
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <Empty title="No policy yet">Policies say what the agent must not touch, beyond the task itself.</Empty>
          )}
        </Panel>
      </div>
    </>
  )
}
