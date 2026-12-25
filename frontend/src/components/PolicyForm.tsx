import { useState } from 'react'

import { useAction } from '../hooks/useApi'
import { api } from '../services/api'
import { KINDS } from '../services/format'
import type { Policy, PolicyInput, PolicyKind, Severity } from '../types'
import { Button, Field, Modal, Problem } from './ui'

const EXAMPLES: [string, Partial<PolicyInput>][] = [
  ['Protect authentication', { text: 'Never modify authentication files.', kind: 'protected_files', patterns: ['auth/', 'login.*', '*auth*.py'] }],
  ['Keep migrations', { text: 'Do not modify database migrations.', kind: 'protected_files', patterns: ['migrations/', '*.sql'] }],
  ['No new packages', { text: 'Do not introduce new external dependencies.', kind: 'no_new_dependencies' }],
  ['Keep endpoints', { text: 'Do not delete existing API endpoints.', kind: 'keep_endpoints' }],
]
const DEMO: [string, Partial<PolicyInput>] = [
  'Practice project: keep preferences',
  { text: 'Existing user preference settings must remain available.', kind: 'protected_files', patterns: ['shelfmate/preferences.py'] },
]
const EMPTY: PolicyInput = { text: '', kind: 'protected_files', patterns: [], terms: [], severity: 'high', enabled: true }

const lines = (text: string) =>
  text
    .split('\n')
    .map((x) => x.trim())
    .filter(Boolean)

export function PolicyForm({ projectId, policy, demo, onClose, onSaved }: { projectId: number; policy?: Policy; demo: boolean; onClose: () => void; onSaved: () => Promise<void> }) {
  const [form, setForm] = useState<PolicyInput>(policy ?? EMPTY)
  const [patterns, setPatterns] = useState(form.patterns.join('\n'))
  const [terms, setTerms] = useState(form.terms.join('\n'))
  const { busy, error, run } = useAction()
  const kind = KINDS[form.kind]

  const save = () =>
    run(async () => {
      const { text, severity, enabled } = form
      const body: PolicyInput = { text, severity, enabled, kind: form.kind, patterns: kind.patterns ? lines(patterns) : [], terms: kind.terms ? lines(terms) : [] }
      if (policy) await api.put(`/projects/${projectId}/policies/${policy.id}`, body)
      else await api.post(`/projects/${projectId}/policies`, body)
      await onSaved()
      onClose()
    })

  return (
    <Modal title={policy ? 'Edit policy' : 'Add a policy'} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault()
          void save()
        }}
      >
        {!policy && (
          <div>
            <p className="text-[13px] text-soft">Start from an example</p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {(demo ? [DEMO, ...EXAMPLES] : EXAMPLES).map(([label, values]) => (
                <Button
                  key={label}
                  className="text-[13px]"
                  onClick={() => {
                    setForm({ ...EMPTY, ...values })
                    setPatterns(values.patterns?.join('\n') ?? '')
                    setTerms('')
                  }}
                >
                  {label}
                </Button>
              ))}
            </div>
          </div>
        )}
        <Field label="Policy in plain words" hint="The AI and the reviewer read this sentence.">
          <textarea className="field min-h-16" required minLength={3} value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-[1fr_140px]">
          <Field label="How to check it">
            <select className="field" value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as PolicyKind })}>
              {Object.entries(KINDS).map(([key, value]) => (
                <option key={key} value={key}>
                  {value.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Severity">
            <select className="field" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value as Severity })}>
              {['critical', 'high', 'medium', 'low'].map((s) => (
                <option key={s} value={s}>
                  {s[0].toUpperCase() + s.slice(1)}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <p className="text-soft">{kind.hint}</p>
        {kind.patterns && (
          <Field label={kind.patterns} hint="One per line, for example src/auth/ or *.sql">
            <textarea className="field min-h-20 font-mono text-[13px]" value={patterns} onChange={(e) => setPatterns(e.target.value)} />
          </Field>
        )}
        {kind.terms && (
          <Field label={kind.terms} hint="One per line. Empty means every line.">
            <textarea className="field min-h-16 font-mono text-[13px]" value={terms} onChange={(e) => setTerms(e.target.value)} />
          </Field>
        )}
        <Problem>{error}</Problem>
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button look="main" type="submit" busy={busy}>
            {policy ? 'Save' : 'Add policy'}
          </Button>
        </div>
      </form>
    </Modal>
  )
}
