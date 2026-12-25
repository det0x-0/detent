import type { ReactNode } from 'react'

import type { Finding } from '../types'
import { EvidenceList, LevelTag, Tag } from './ui'

export function FindingCard({ finding, select }: { finding: Finding; select?: ReactNode }) {
  const ai = finding.source === 'ai'
  return (
    <article className="border-b border-line p-4 last:border-0">
      <div className="flex flex-wrap items-center gap-2">
        {select}
        <LevelTag level={finding.severity} />
        <Tag tone="plain">{ai ? 'AI-generated' : 'Fixed check'}</Tag>
        {finding.accepted && <Tag tone="plain">Accepted risk</Tag>}
        {ai && <span className="text-[13px] text-soft">Confidence of the AI: {finding.confidence}</span>}
      </div>
      <h3 className="mt-2 font-semibold break-words">{finding.title}</h3>
      {!finding.title.endsWith(finding.explanation) && <p className="max-w-[80ch] text-soft">{finding.explanation}</p>}
      <div className="mt-3">
        <EvidenceList items={finding.evidence} />
      </div>
      <dl className="mt-3 grid gap-x-4 gap-y-1 sm:grid-cols-[max-content_1fr]">
        {finding.policy && ai && (
          <>
            <dt className="text-faint">Policy</dt>
            <dd>{finding.policy}</dd>
          </>
        )}
        <dt className="text-faint">Recommended</dt>
        <dd className="max-w-[80ch]">{finding.action}</dd>
      </dl>
    </article>
  )
}
