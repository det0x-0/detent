import { useState } from 'react'

import { useAction } from '../hooks/useApi'
import { useWorkspace } from '../hooks/useWorkspace'
import { api } from '../services/api'
import type { Project } from '../types'
import { Button, Field, Modal, Problem } from './ui'

const DEMO_TASK = 'Improve the recommendation function. Do not remove, disable or modify existing user preference options.'

export function ProjectForm({ project, onClose }: { project?: Project; onClose: () => void }) {
  const { health, reload, chooseProject } = useWorkspace()
  const { busy, error, run } = useAction()
  const [form, setForm] = useState({
    name: project?.name ?? '',
    path: project?.path ?? '',
    description: project?.description ?? '',
    task: project?.task ?? '',
    test_command: project?.test_command ?? '',
    test_timeout: String(project?.test_timeout ?? 120),
    ignored: project?.ignored.join('\n') ?? '',
  })
  const set = (key: keyof typeof form) => (event: { target: { value: string } }) => setForm({ ...form, [key]: event.target.value })

  const save = () =>
    run(async () => {
      const { path, ...rest } = form
      const body = { ...rest, test_timeout: Number(form.test_timeout) || 120, ignored: form.ignored.split('\n').map((x) => x.trim()).filter(Boolean) }
      if (project) await api.patch(`/projects/${project.id}`, body)
      else chooseProject((await api.post<Project>('/projects', { ...body, path })).id)
      await reload()
      onClose()
    })

  return (
    <Modal title={project ? `Edit ${project.name}` : 'Register a project'} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault()
          void save()
        }}
      >
        {!project && health?.demo_path && (
          <Button
            onClick={() => setForm({ ...form, name: 'Shelfmate (practice project)', path: health.demo_path!, description: 'A small, fictional reading app.', task: DEMO_TASK, test_command: 'pytest' })}
          >
            Fill in the practice project
          </Button>
        )}
        <Field label="Name">
          <input className="field" required value={form.name} onChange={set('name')} />
        </Field>
        <Field label="Folder" hint={project ? 'The folder cannot be changed. Register it as a new project instead.' : 'The full path on this computer.'}>
          <input className="field font-mono text-[13px]" required disabled={!!project} value={form.path} onChange={set('path')} placeholder="C:\Projects\my-app" />
        </Field>
        <Field label="Original task" hint="The exact instruction that you give to the coding agent.">
          <textarea className="field min-h-24" value={form.task} onChange={set('task')} />
        </Field>
        <Field label="Description" hint="Optional.">
          <input className="field" value={form.description} onChange={set('description')} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-[1fr_120px]">
          <Field label="Test command" hint="Runs on this computer during each audit.">
            <input className="field font-mono text-[13px]" value={form.test_command} onChange={set('test_command')} placeholder="pytest" />
          </Field>
          <Field label="Time limit" hint="Seconds">
            <input className="field" type="number" min={1} max={3600} value={form.test_timeout} onChange={set('test_timeout')} />
          </Field>
        </div>
        <Field label="Ignored paths" hint="Optional, one per line. .git, node_modules, .venv, dist and similar folders are always ignored.">
          <textarea className="field min-h-16 font-mono text-[13px]" value={form.ignored} onChange={set('ignored')} placeholder="logs/" />
        </Field>
        <Problem>{error}</Problem>
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button look="main" type="submit" busy={busy}>
            {project ? 'Save' : 'Register project'}
          </Button>
        </div>
      </form>
    </Modal>
  )
}
