import { useEffect, useState } from 'react'

import type { CorrectionEmailDraft } from '../lib/types'

interface ConfirmDialogProps {
  open: boolean
  title: string
  description: string
  confirmLabel: string
  busy?: boolean
  onCancel: () => void
  onConfirm: () => void
}

export function ConfirmDialog({
  busy = false,
  confirmLabel,
  description,
  onCancel,
  onConfirm,
  open,
  title,
}: ConfirmDialogProps) {
  useEscape(open && !busy, onCancel)
  if (!open) return null

  return (
    <ModalShell title={title} onBackdrop={busy ? undefined : onCancel}>
      <p className="mt-3 text-sm leading-6 text-stone-600">{description}</p>
      <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
        <button type="button" disabled={busy} onClick={onCancel} className="secondary-action">
          Cancel
        </button>
        <button type="button" disabled={busy} onClick={onConfirm} className="danger-action">
          {busy ? 'Deleting…' : confirmLabel}
        </button>
      </div>
    </ModalShell>
  )
}

interface RejectDialogProps {
  open: boolean
  busy: boolean
  error: string | null
  onCancel: () => void
  onReject: (reason: string) => void
}

export function RejectDialog({ open, busy, error, onCancel, onReject }: RejectDialogProps) {
  const [reason, setReason] = useState('')
  useEscape(open && !busy, onCancel)

  if (!open) return null
  const normalized = reason.trim()

  return (
    <ModalShell title="Reject this review" onBackdrop={busy ? undefined : onCancel}>
      <p className="mt-3 text-sm leading-6 text-stone-600">
        Rejection stores the reason and finalizes this review. Any unsaved field or GL edits will
        not be included.
      </p>
      <label className="mt-5 block text-sm font-semibold text-stone-800" htmlFor="rejection-reason">
        Reason <span className="text-coral-600">*</span>
      </label>
      <textarea
        id="rejection-reason"
        value={reason}
        rows={4}
        maxLength={500}
        disabled={busy}
        autoFocus
        onChange={(event) => setReason(event.currentTarget.value)}
        className="review-input mt-2 resize-y border-stone-300 bg-white"
      />
      <div className="mt-1 flex justify-between gap-3 text-xs text-stone-500">
        <span>Required, 1–500 characters</span>
        <span>{reason.length}/500</span>
      </div>
      {error !== null && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
        <button type="button" disabled={busy} onClick={onCancel} className="secondary-action">
          Cancel
        </button>
        <button
          type="button"
          disabled={busy || normalized.length === 0}
          onClick={() => onReject(normalized)}
          className="danger-action"
        >
          {busy ? 'Rejecting…' : 'Reject review'}
        </button>
      </div>
    </ModalShell>
  )
}

interface CorrectionEmailDialogProps {
  open: boolean
  loading: boolean
  draft: CorrectionEmailDraft | null
  error: string | null
  onClose: () => void
}

export function CorrectionEmailDialog({
  draft,
  error,
  loading,
  onClose,
  open,
}: CorrectionEmailDialogProps) {
  const [copyStatus, setCopyStatus] = useState<'idle' | 'copied' | 'failed'>('idle')
  useEscape(open && !loading, onClose)
  if (!open) return null

  async function copyEmail() {
    if (draft === null) return
    const text = `To: ${draft.recipientName}\nSubject: ${draft.subject}\n\n${draft.body}`
    try {
      await navigator.clipboard.writeText(text)
      setCopyStatus('copied')
    } catch {
      setCopyStatus('failed')
    }
  }

  return (
    <ModalShell title="Supplier correction email" wide onBackdrop={loading ? undefined : onClose}>
      {loading ? (
        <div aria-live="polite" aria-busy="true" className="mt-6 flex items-center gap-3 rounded-2xl bg-forest-50 p-5 text-sm text-forest-900">
          <span className="h-5 w-5 animate-spin rounded-full border-2 border-forest-200 border-t-forest-700" />
          Generating one read-only draft from normalized fields and eligible issues.
        </div>
      ) : error !== null ? (
        <div role="alert" className="mt-5 rounded-2xl border border-red-200 bg-red-50 p-4 text-sm leading-6 text-red-800">
          {error}
        </div>
      ) : draft !== null ? (
        <div className="mt-5 space-y-4">
          <ReadOnlyValue label="Recipient name" value={draft.recipientName} />
          <ReadOnlyValue label="Subject" value={draft.subject} />
          <label className="block text-sm font-semibold text-stone-800">
            Body
            <textarea
              readOnly
              rows={12}
              value={draft.body}
              className="review-input mt-2 resize-none border-stone-200 bg-stone-50 font-mono text-sm leading-6 text-stone-700"
            />
          </label>
        </div>
      ) : null}

      {copyStatus === 'copied' && (
        <p role="status" className="mt-3 text-sm text-emerald-700">Email copied to the clipboard.</p>
      )}
      {copyStatus === 'failed' && (
        <p role="alert" className="mt-3 text-sm leading-6 text-red-700">
          Clipboard access failed. Select the read-only fields above and copy them manually.
        </p>
      )}

      <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
        <button type="button" disabled={loading} onClick={onClose} className="secondary-action">
          Close
        </button>
        {draft !== null && error === null && (
          <button type="button" onClick={() => void copyEmail()} className="primary-action">
            Copy email
          </button>
        )}
      </div>
    </ModalShell>
  )
}

function ModalShell({
  children,
  onBackdrop,
  title,
  wide = false,
}: {
  children: React.ReactNode
  onBackdrop?: () => void
  title: string
  wide?: boolean
}) {
  return (
    <div
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onBackdrop?.()
      }}
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-stone-950/55 p-4 backdrop-blur-sm"
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="dialog-title"
        className={`max-h-[calc(100vh-2rem)] w-full overflow-y-auto rounded-3xl bg-white p-6 shadow-2xl sm:p-7 ${
          wide ? 'max-w-3xl' : 'max-w-lg'
        }`}
      >
        <h2 id="dialog-title" className="text-2xl font-semibold tracking-tight text-stone-950">
          {title}
        </h2>
        {children}
      </section>
    </div>
  )
}

function ReadOnlyValue({ label, value }: { label: string; value: string }) {
  return (
    <label className="block text-sm font-semibold text-stone-800">
      {label}
      <input readOnly value={value} className="review-input mt-2 border-stone-200 bg-stone-50" />
    </label>
  )
}

function useEscape(enabled: boolean, onEscape: () => void) {
  useEffect(() => {
    if (!enabled) return
    function handleKey(event: KeyboardEvent) {
      if (event.key === 'Escape') onEscape()
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [enabled, onEscape])
}
