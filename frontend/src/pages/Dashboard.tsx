import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { LevelTag, Loading, PageHead, Panel, Problem, ReviewTag } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { useWorkspace } from '../hooks/useWorkspace'
import { DECISION, plural, shortDay, when } from '../services/format'
import type { Decision, RiskLevel, Stats } from '../types'

const LEVELS: [RiskLevel, string, string][] = [
  ['critical', 'Critical', '#dc3c3d'],
  ['high', 'High', '#f18a59'],
  ['medium', 'Medium', '#fbb315'],
  ['low', 'Low', '#828c93'],
  ['clear', 'Clear', '#0aac23'],
]
const AXIS = { fill: '#a4adb3', fontSize: 12 }

export function Dashboard() {
  const { data, error } = useApi<Stats>('/stats', 3000)
  const { audits, chooseAudit } = useWorkspace()
  if (!data) return error ? <Problem>{error}</Problem> : <Loading />

  const waiting = audits.filter((a) => a.state === 'done' && ['pending', 'investigating'].includes(a.review_status)).slice(0, 6)
  const numbers: [string, number, string][] = [
    ['Registered projects', data.projects, '/monitor'],
    ['Active sessions', data.active_sessions, '/monitor'],
    ['Files monitored', data.files_monitored, '/monitor'],
    ['Detected changes', data.total_changes, '/changes'],
    ['Failed checks, open audits', data.failed_checks, '/verification'],
    ['Pending reviews', data.pending_reviews, '/review'],
  ]
  return (
    <>
      <PageHead title="Dashboard" text="What the agents really changed, and what still needs a decision." />
      <dl className="grid grid-cols-2 overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-3 xl:grid-cols-6" style={{ gap: 1 }}>
        {numbers.map(([label, value, to]) => (
          <Link key={label} to={to} className="flex flex-col-reverse justify-end bg-panel px-4 py-3 hover:bg-raised">
            <dt className="text-[13px] text-soft">{label}</dt>
            <dd className="text-2xl font-semibold tabular-nums">{value.toLocaleString()}</dd>
          </Link>
        ))}
      </dl>

      <div className="mt-4 grid gap-4 lg:grid-cols-[3fr_2fr]">
        <Panel title="Detected changes per day">
          {data.total_changes ? (
            <ResponsiveContainer width="100%" height={210}>
              <BarChart data={data.changes_per_day} margin={{ top: 6, right: 4, left: -24, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="#2b3136" />
                <XAxis dataKey="day" tickFormatter={shortDay} tick={AXIS} axisLine={{ stroke: '#3a4248' }} tickLine={false} minTickGap={24} />
                <YAxis allowDecimals={false} tick={AXIS} axisLine={false} tickLine={false} />
                <Tooltip
                  cursor={{ fill: '#ffffff0a' }}
                  isAnimationActive={false}
                  content={({ active, payload }) =>
                    active && payload?.length ? (
                      <div className="rounded-md border border-line bg-raised px-3 py-2">
                        <p className="font-semibold">{plural(Number(payload[0].value), 'change')}</p>
                        <p className="text-soft">{shortDay(payload[0].payload.day)}</p>
                      </div>
                    ) : null
                  }
                />
                <Bar dataKey="changes" fill="#338ced" radius={[4, 4, 0, 0]} maxBarSize={26} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p className="py-10 text-center text-soft">Changes appear here as soon as a monitored project changes.</p>
          )}
        </Panel>
        <Panel title="Risk of all audits" side={<span className="text-soft">{plural(data.audits, 'audit')}</span>}>
          {data.audits ? (
            <ResponsiveContainer width="100%" height={210}>
              <BarChart data={LEVELS.map(([key, label]) => ({ label, number: data.risk[key] }))} layout="vertical" margin={{ top: 0, right: 28, left: 0, bottom: 0 }}>
                <XAxis type="number" hide allowDecimals={false} />
                <YAxis type="category" dataKey="label" width={62} tick={{ ...AXIS, fontSize: 13 }} axisLine={false} tickLine={false} />
                <Bar dataKey="number" radius={[0, 4, 4, 0]} barSize={16} isAnimationActive={false}>
                  {LEVELS.map(([key, , color]) => (
                    <Cell key={key} fill={color} />
                  ))}
                  <LabelList dataKey="number" position="right" fill="#e8eaeb" fontSize={13} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p className="py-10 text-center text-soft">Run an audit to see its risk level here.</p>
          )}
        </Panel>
      </div>

      <div className="mt-4 grid items-start gap-4 lg:grid-cols-[3fr_2fr]">
        <Panel title="Recent activity" flush>
          {data.activity.length ? (
            <ul className="divide-y divide-line">
              {data.activity.map((item, i) => (
                <li key={i} className="grid grid-cols-[auto_1fr] gap-x-4 px-4 py-2 sm:grid-cols-[132px_1fr_auto]">
                  <time className="text-soft tabular-nums">{when(item.at)}</time>
                  <span className={`min-w-0 break-words ${item.kind === 'change' ? 'font-mono text-[13px]' : ''}`}>
                    {item.kind === 'review' ? `${item.text} ${DECISION[item.detail as Decision]} (audit ${item.audit_id})` : item.kind === 'audit' ? `${item.text} ${item.detail === 'done' ? 'finished' : item.detail}` : item.text}
                  </span>
                  <span className="hidden text-soft sm:block">{item.project}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="px-4 py-8 text-center text-soft">
              Nothing happened yet. <Link to="/monitor" className="text-accent underline underline-offset-2">Register a project</Link> to begin.
            </p>
          )}
        </Panel>
        <Panel title="Waiting for a decision" flush>
          {waiting.length ? (
            <ul className="divide-y divide-line">
              {waiting.map((audit) => (
                <li key={audit.id}>
                  <Link to="/review" onClick={() => chooseAudit(audit)} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 hover:bg-raised">
                    <span className="w-8 text-lg font-semibold tabular-nums">{audit.risk?.score}</span>
                    <span className="min-w-0 flex-1">
                      {audit.project_name}, audit {audit.id}
                      <span className="block text-[13px] text-soft">
                        {plural(audit.changed_files, 'file')}, {plural(audit.failed, 'failed check')}
                      </span>
                    </span>
                    {audit.risk && <LevelTag level={audit.risk.level} />}
                    {audit.review_status === 'investigating' && <ReviewTag status="investigating" />}
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="px-4 py-8 text-center text-soft">No audit is waiting.</p>
          )}
        </Panel>
      </div>
    </>
  )
}
