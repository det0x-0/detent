import type { Diff } from '../types'

interface Row {
  kind: 'add' | 'del' | 'same' | 'hunk'
  old: number | null
  now: number | null
  text: string
}

function parse(diff: string): Row[] {
  const rows: Row[] = []
  let old = 0
  let now = 0
  let inside = false
  for (const line of diff.split('\n')) {
    const hunk = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)/.exec(line)
    if (hunk) {
      old = Number(hunk[1])
      now = Number(hunk[2])
      inside = true
      rows.push({ kind: 'hunk', old: null, now: null, text: line })
    } else if (!inside) continue
    else if (line.startsWith('+')) rows.push({ kind: 'add', old: null, now: now++, text: line.slice(1) })
    else if (line.startsWith('-')) rows.push({ kind: 'del', old: old++, now: null, text: line.slice(1) })
    else if (line.startsWith('\\')) rows.push({ kind: 'hunk', old: null, now: null, text: line.slice(2) })
    else rows.push({ kind: 'same', old: old++, now: now++, text: line.slice(1) })
  }
  return rows
}

const LOOK = { add: 'bg-pass/10', del: 'bg-fail/10', same: '', hunk: 'bg-raised text-faint' }
const LIMIT = 1500

export function DiffView({ diff }: { diff: Diff }) {
  if (!diff.diff) return <p className="p-4 text-soft">{diff.note || 'There is nothing to show for this file.'}</p>
  const rows = parse(diff.diff)
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse font-mono text-[12.5px] leading-5">
        <tbody>
          {rows.slice(0, LIMIT).map((row, i) => (
            <tr key={i} className={`align-top ${LOOK[row.kind]}`}>
              <td className="w-12 min-w-12 pr-2 text-right text-faint select-none">{row.old}</td>
              <td className="w-12 min-w-12 pr-2 text-right text-faint select-none">{row.now}</td>
              <td className={`w-5 select-none ${row.kind === 'add' ? 'text-pass' : 'text-fail'}`}>{row.kind === 'add' ? '+' : row.kind === 'del' ? '−' : ''}</td>
              <td className="pr-4 [overflow-wrap:anywhere] whitespace-pre-wrap">{row.text || ' '}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > LIMIT && <p className="p-3 text-soft">{rows.length - LIMIT} more lines are not shown here. The audit report contains the whole diff.</p>}
    </div>
  )
}
