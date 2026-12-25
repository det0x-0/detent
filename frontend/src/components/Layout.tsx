import { Activity, Bot, ClipboardCheck, FileDiff, History, LayoutDashboard, ListChecks, type LucideIcon } from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'

import { useWorkspace } from '../hooks/useWorkspace'
import { Problem } from './ui'

const PAGES: [string, string, LucideIcon][] = [
  ['/', 'Dashboard', LayoutDashboard],
  ['/monitor', 'Project monitor', Activity],
  ['/changes', 'Change explorer', FileDiff],
  ['/verification', 'Verification center', ListChecks],
  ['/ai', 'AI audit', Bot],
  ['/review', 'Review center', ClipboardCheck],
  ['/history', 'Audit history', History],
]

export function Layout() {
  const { projects, project, chooseProject, audits, health, error } = useWorkspace()
  const waiting = audits.filter((a) => a.state === 'done' && ['pending', 'investigating'].includes(a.review_status)).length
  const badge: Record<string, number> = { '/changes': project?.changed_files ?? 0, '/review': waiting }
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[232px_1fr]">
      <aside className="border-b border-line bg-panel lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:border-r lg:border-b-0">
        <div className="flex items-center gap-2.5 px-4 pt-4 pb-3">
          <img src="/favicon.svg" alt="" className="size-8" />
          <div>
            <p className="leading-tight font-semibold">Detent</p>
            <p className="text-xs text-soft">AI Agent Verification Platform</p>
          </div>
        </div>
        <div className="px-3 pb-3">
          <select aria-label="Project" className="field" value={project?.id ?? ''} onChange={(e) => chooseProject(Number(e.target.value))} disabled={!projects?.length}>
            {!project && <option value="">{projects?.length ? 'Choose a project' : 'No project yet'}</option>}
            {projects?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
        <nav aria-label="Main" className="flex gap-1 overflow-x-auto px-2 pb-2 lg:block lg:space-y-0.5">
          {PAGES.map(([to, label, Icon]) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-2.5 py-1.5 whitespace-nowrap ${isActive ? 'bg-raised font-medium text-ink [&>svg]:text-accent' : 'text-soft hover:bg-raised/60 hover:text-ink'}`
              }
            >
              <Icon size={16} aria-hidden />
              {label}
              {badge[to] > 0 && <span className="ml-auto rounded bg-ground px-1.5 text-xs text-ink tabular-nums">{badge[to]}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto hidden border-t border-line px-4 py-3 text-[13px] lg:block">
          <p className="flex items-center gap-2">
            <span className={`size-2 shrink-0 rounded-full ${health?.ai.ready ? 'bg-pass' : 'bg-warn'}`} aria-hidden />
            {health ? (health.ai.ready ? 'OmniRoute connected' : 'AI analysis unavailable') : 'Checking OmniRoute'}
          </p>
          {health && <p className="mt-0.5 break-words text-soft">{health.ai.code === 'ready' ? health.ai.model : health.ai.message}</p>}
        </div>
      </aside>
      <main className="min-w-0 px-4 py-6 sm:px-7">
        <div className="mx-auto max-w-[1280px]">
          {error && (
            <div className="mb-4">
              <Problem>{error}</Problem>
            </div>
          )}
          <Outlet />
        </div>
      </main>
    </div>
  )
}
