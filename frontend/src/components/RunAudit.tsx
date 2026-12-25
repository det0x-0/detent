import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import { useAction } from '../hooks/useApi'
import { useWorkspace } from '../hooks/useWorkspace'
import { api } from '../services/api'
import type { Project } from '../types'
import { Button, Field, Modal, Problem } from './ui'

export function RunAudit({ project, onClose }: { project: Project; onClose: () => void }) {
  const [summary, setSummary] = useState('')
  const { busy, error, run } = useAction()
  const { chooseAudit, reload, health } = useWorkspace()
  const navigate = useNavigate()
  const { pathname } = useLocation()

  const start = () =>
    run(async () => {
      const { id } = await api.post<{ id: number }>(`/projects/${project.id}/audit`, { agent_summary: summary })
      await reload()
      chooseAudit({ id, project_id: project.id })
      onClose()
      if (!['/verification', '/ai', '/review'].includes(pathname)) navigate('/verification')
    })

  return (
    <Modal title={`Audit ${project.name}`} onClose={onClose}>
      <div className="space-y-4">
        <Field label="What does the agent say it did?" hint="Optional. Detent treats it as a claim and compares it with the real changes.">
          <textarea className="field min-h-28" value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="Paste the final message of the coding agent" />
        </Field>
        <ul className="list-disc space-y-1 pl-5 text-soft">
          <li>
            {project.test_command ? (
              <>
                Runs <code className="font-mono text-ink">{project.test_command}</code> in the project folder.
              </>
            ) : (
              'No test command is set, so no tests will run.'
            )}
          </li>
          <li>{health?.ai.ready ? `Sends the diffs to ${health.ai.model} through OmniRoute. Files that can hold secrets are never sent.` : 'The AI analysis is unavailable right now. All fixed checks still run.'}</li>
        </ul>
        <Problem>{error}</Problem>
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button look="main" busy={busy} onClick={start}>
            Run audit
          </Button>
        </div>
      </div>
    </Modal>
  )
}
