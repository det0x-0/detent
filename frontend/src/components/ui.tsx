import { AlertTriangle, Check, CircleDashed, Eye, Loader2, Minus, OctagonAlert, ShieldCheck, X, type LucideIcon } from 'lucide-react'
import { useEffect, useRef, type ButtonHTMLAttributes, type ReactNode } from 'react'

import { REVIEW } from '../services/format'
import type { Change, CheckStatus, Evidence, ReviewStatus, RiskLevel } from '../types'

type Tone = 'pass' | 'warn' | 'high' | 'fail' | 'plain'
const TONES: Record<Tone, string> = {
  pass: 'text-pass border-pass/35 bg-pass/8',
  warn: 'text-warn border-warn/35 bg-warn/8',
  high: 'text-high border-high/35 bg-high/8',
  fail: 'text-fail border-fail/40 bg-fail/10',
  plain: 'text-soft border-line bg-raised',
}

export function Tag({ tone, icon: Icon, children }: { tone: Tone; icon?: LucideIcon; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded border px-1.5 py-px text-xs font-medium whitespace-nowrap ${TONES[tone]}`}>
      {Icon && <Icon size={12} aria-hidden />}
      {children}
    </span>
  )
}

const STATUS: Record<CheckStatus | 'not_verified', [Tone, LucideIcon, string]> = {
  PASS: ['pass', Check, 'PASS'],
  WARNING: ['warn', AlertTriangle, 'WARNING'],
  FAIL: ['fail', X, 'FAIL'],
  SKIPPED: ['plain', Minus, 'NOT RUN'],
  not_verified: ['plain', CircleDashed, 'Not verified yet'],
}
export function StatusTag({ status }: { status: CheckStatus | 'not_verified' }) {
  const [tone, icon, label] = STATUS[status]
  return (
    <Tag tone={tone} icon={icon}>
      {label}
    </Tag>
  )
}

const LEVEL: Record<RiskLevel, [Tone, LucideIcon]> = {
  critical: ['fail', OctagonAlert],
  high: ['high', AlertTriangle],
  medium: ['warn', AlertTriangle],
  low: ['plain', Minus],
  clear: ['pass', ShieldCheck],
}
export function LevelTag({ level }: { level: RiskLevel }) {
  const [tone, icon] = LEVEL[level]
  return (
    <Tag tone={tone} icon={icon}>
      {level[0].toUpperCase() + level.slice(1)}
    </Tag>
  )
}

const REVIEW_TONE: Record<ReviewStatus, [Tone, LucideIcon]> = {
  pending: ['warn', CircleDashed],
  approved: ['pass', Check],
  rejected: ['fail', X],
  investigating: ['high', Eye],
  not_needed: ['plain', Minus],
}
export function ReviewTag({ status }: { status: ReviewStatus }) {
  const [tone, icon] = REVIEW_TONE[status]
  return (
    <Tag tone={tone} icon={icon}>
      {REVIEW[status]}
    </Tag>
  )
}

const TYPE: Record<Change['type'], [string, string]> = {
  added: ['A', 'text-pass'],
  modified: ['M', 'text-accent'],
  deleted: ['D', 'text-fail'],
  renamed: ['R', 'text-warn'],
}
export function TypeMark({ type }: { type: Change['type'] }) {
  return (
    <span className={`w-4 shrink-0 text-center font-mono text-xs font-semibold ${TYPE[type][1]}`} title={type} aria-label={type}>
      {TYPE[type][0]}
    </span>
  )
}

export function Counts({ additions, deletions }: { additions: number | null; deletions: number | null }) {
  if (additions === null) return <span className="text-xs text-faint">no line count</span>
  return (
    <span className="font-mono text-xs whitespace-nowrap">
      <span className="text-pass">+{additions}</span> <span className="text-fail">−{deletions}</span>
    </span>
  )
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  look?: 'main' | 'normal' | 'quiet' | 'danger'
  icon?: LucideIcon
  busy?: boolean
}
const LOOKS = {
  main: 'bg-ink text-ground hover:bg-white font-medium',
  normal: 'border border-[#3a4248] bg-raised hover:border-faint',
  quiet: 'text-soft hover:bg-raised hover:text-ink',
  danger: 'border border-fail/50 text-fail hover:bg-fail/10',
}
export function Button({ look = 'normal', icon: Icon, busy, children, className = '', disabled, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || busy}
      className={`inline-flex min-h-8 items-center justify-center gap-1.5 rounded-md px-3 py-1 whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${LOOKS[look]} ${className}`}
    >
      {busy ? <Loader2 size={15} className="animate-spin" aria-hidden /> : Icon && <Icon size={15} aria-hidden />}
      {children}
    </button>
  )
}

export function Panel({ title, side, children, flush }: { title?: ReactNode; side?: ReactNode; children: ReactNode; flush?: boolean }) {
  return (
    <section className="min-w-0 rounded-lg border border-line bg-panel">
      {title && (
        <header className="flex min-h-12 flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2">
          <h2 className="font-semibold">{title}</h2>
          {side}
        </header>
      )}
      <div className={flush ? '' : 'p-4'}>{children}</div>
    </section>
  )
}

export function PageHead({ title, text, side }: { title: string; text: string; side?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        <p className="max-w-[70ch] text-soft">{text}</p>
      </div>
      {side}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-4 py-10 text-center">
      <p className="font-medium">{title}</p>
      <div className="mx-auto mt-1 max-w-[52ch] text-soft">{children}</div>
    </div>
  )
}

export function Problem({ children }: { children: ReactNode }) {
  if (!children) return null
  return (
    <p role="alert" className="flex gap-2 rounded-md border border-fail/40 bg-fail/10 px-3 py-2">
      <OctagonAlert size={16} className="mt-0.5 shrink-0 text-fail" aria-hidden />
      <span className="min-w-0 break-words">{children}</span>
    </p>
  )
}

export function Note({ children }: { children: ReactNode }) {
  return (
    <p className="flex gap-2 rounded-md border border-warn/30 bg-warn/8 px-3 py-2">
      <AlertTriangle size={16} className="mt-0.5 shrink-0 text-warn" aria-hidden />
      <span className="min-w-0 break-words">{children}</span>
    </p>
  )
}

export function Loading() {
  return (
    <p className="flex items-center gap-2 p-4 text-soft">
      <Loader2 size={16} className="animate-spin" aria-hidden /> Loading
    </p>
  )
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="font-medium">{label}</span>
      {hint && <span className="block text-[13px] text-soft">{hint}</span>}
      <span className="mt-1.5 block">{children}</span>
    </label>
  )
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])
  return (
    <dialog
      ref={ref}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      aria-label={title}
      className="m-auto w-[min(620px,calc(100vw-24px))] rounded-xl border border-line bg-panel text-ink"
    >
      <header className="flex items-center justify-between border-b border-line px-5 py-3">
        <h2 className="text-base font-semibold">{title}</h2>
        <Button look="quiet" icon={X} onClick={onClose} aria-label="Close" className="px-2" />
      </header>
      <div className="p-5">{children}</div>
    </dialog>
  )
}

export function EvidenceList({ items }: { items: Evidence[] }) {
  if (!items.length) return null
  return (
    <ul className="rounded-md border border-line bg-ground py-1.5 font-mono text-[12.5px] leading-5">
      {items.map((item, i) => (
        <li key={i} className="flex flex-col px-3 sm:flex-row sm:gap-3">
          {item.path && (
            <span className="break-all text-faint sm:max-w-[45%] sm:shrink-0">
              {item.path}
              {item.line ? `:${item.line}` : ''}
            </span>
          )}
          <span className={`min-w-0 break-words whitespace-pre-wrap ${item.text.startsWith('+ ') ? 'text-pass' : item.text.startsWith('- ') ? 'text-fail' : 'text-soft'}`}>{item.text}</span>
        </li>
      ))}
    </ul>
  )
}
