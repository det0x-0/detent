import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'

import type { AuditRow, Health, Project } from '../types'
import { useApi } from './useApi'

interface Workspace {
  projects: Project[] | null
  audits: AuditRow[]
  health: Health | null
  error: string
  project: Project | null
  /** The chosen audit, or the newest one of the chosen project. */
  auditId: number | null
  chooseProject: (id: number) => void
  chooseAudit: (audit: { id: number; project_id: number }) => void
  reload: () => Promise<void>
}

const Context = createContext<Workspace | null>(null)

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const projects = useApi<Project[]>('/projects', 2000)
  const audits = useApi<AuditRow[]>('/audits', 2000)
  const health = useApi<Health>('/health', 15000)
  const [projectId, setProjectId] = useState(() => Number(localStorage.getItem('detent.project')) || 0)
  const [audit, setAudit] = useState<{ id: number; project_id: number } | null>(null)

  const chooseProject = useCallback((id: number) => {
    localStorage.setItem('detent.project', String(id))
    setProjectId(id)
    setAudit(null)
  }, [])
  const chooseAudit = useCallback((next: { id: number; project_id: number }) => {
    localStorage.setItem('detent.project', String(next.project_id))
    setProjectId(next.project_id)
    setAudit(next)
  }, [])
  const { reload: reloadProjects } = projects
  const { reload: reloadAudits } = audits
  const reload = useCallback(async () => {
    await Promise.all([reloadProjects(), reloadAudits()])
  }, [reloadProjects, reloadAudits])

  const value = useMemo<Workspace>(() => {
    const list = projects.data
    const rows = audits.data ?? []
    const project = list?.find((p) => p.id === projectId) ?? (audit ? null : (list?.[0] ?? null))
    return {
      projects: list,
      audits: rows,
      health: health.data,
      error: projects.error,
      project,
      auditId: audit?.id ?? rows.find((a) => a.project_id === project?.id)?.id ?? null,
      chooseProject,
      chooseAudit,
      reload,
    }
  }, [projects.data, projects.error, audits.data, health.data, projectId, audit, chooseProject, chooseAudit, reload])
  return <Context.Provider value={value}>{children}</Context.Provider>
}

// oxlint-disable-next-line react/only-export-components
export function useWorkspace(): Workspace {
  const value = useContext(Context)
  if (!value) throw new Error('useWorkspace needs its provider')
  return value
}
