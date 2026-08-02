import { useState } from 'react'

import { ConfirmDialog } from './Dialogs'
import { formatFileSize } from '../lib/files'
import type { ReviewSummary } from '../lib/types'

interface HistoryScreenProps {
  items: ReviewSummary[]
  loading: boolean
  error: string | null
  openingId: string | null
  onOpen: (id: string) => void
  onDelete: (id: string) => Promise<void>
  onRefresh: () => void
  onNewReview: () => void
}

export function HistoryScreen({
  error,
  items,
  loading,
  onDelete,
  onNewReview,
  onOpen,
  onRefresh,
  openingId,
}: HistoryScreenProps) {
  const [deleteTarget, setDeleteTarget] = useState<ReviewSummary | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  async function confirmDelete() {
    if (deleteTarget === null) return
    setDeleting(true)
    setDeleteError(null)
    try {
      await onDelete(deleteTarget.id)
      setDeleteTarget(null)
    } catch (reason: unknown) {
      setDeleteError(reason instanceof Error ? reason.message : 'The review could not be deleted.')
    } finally {
      setDeleting(false)
    }
  }

  return (
    <main className="px-4 py-5 sm:px-6 sm:py-8 lg:px-8">
      <div className="mx-auto max-w-7xl">
        <div className="flex flex-col gap-5 rounded-[1.75rem] border border-white/70 bg-white/90 p-6 shadow-xl shadow-stone-900/[0.07] sm:flex-row sm:items-end sm:justify-between sm:p-8">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-coral-600">
              Local review history
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-stone-950 sm:text-4xl">
              Reopen every lifecycle state
            </h1>
            <p className="mt-3 max-w-2xl text-sm leading-6 text-stone-600">
              Uploaded, failed, ready, approved, and rejected work stays local until you explicitly
              delete it. Newest activity appears first.
            </p>
          </div>
          <button type="button" onClick={onNewReview} className="primary-action shrink-0">
            New review
          </button>
        </div>

        {error !== null && (
          <div role="alert" className="mt-6 rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            {error}{' '}
            <button type="button" onClick={onRefresh} className="font-semibold underline underline-offset-4">
              Retry history
            </button>
          </div>
        )}

        {loading ? (
          <div aria-live="polite" aria-busy="true" className="mt-6 flex items-center gap-3 rounded-3xl border border-stone-200 bg-white p-8 text-sm text-stone-600">
            <span className="h-5 w-5 animate-spin rounded-full border-2 border-stone-200 border-t-forest-700" />
            Loading local review history…
          </div>
        ) : items.length === 0 && error === null ? (
          <section className="mt-6 rounded-3xl border border-dashed border-stone-300 bg-white/70 p-10 text-center">
            <h2 className="text-xl font-semibold text-stone-900">No reviews yet</h2>
            <p className="mt-2 text-sm text-stone-500">
              Upload a fictional invoice or receipt to create the first local review.
            </p>
            <button type="button" onClick={onNewReview} className="primary-action mt-5">
              Start a review
            </button>
          </section>
        ) : (
          <ul className="mt-6 space-y-4">
            {items.map((item) => (
              <li key={item.id} className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6">
                <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <HistoryStatus status={item.status} />
                      {item.documentType !== null && (
                        <span className="rounded-full bg-stone-100 px-2.5 py-1 text-xs font-semibold capitalize text-stone-600">
                          {item.documentType}
                        </span>
                      )}
                    </div>
                    <h2 className="mt-3 truncate text-lg font-semibold text-stone-950">
                      {item.vendorName ?? item.originalFilename}
                    </h2>
                    <p className="mt-1 truncate text-sm text-stone-500">
                      {item.vendorName === null ? formatFileSize(item.sizeBytes) : item.originalFilename}
                      {item.invoiceNumber !== null ? ` · ${item.invoiceNumber}` : ''}
                    </p>
                  </div>

                  <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:min-w-[31rem]">
                    <HistoryMetric
                      label="Total"
                      value={
                        item.invoiceTotal === null
                          ? '—'
                          : `${item.currency ?? ''} ${item.invoiceTotal}`.trim()
                      }
                    />
                    <HistoryMetric label="Issues" value={String(item.issueCount)} />
                    <HistoryMetric label="Errors" value={String(item.errorCount)} danger={item.errorCount > 0} />
                    <HistoryMetric label="Updated" value={formatTimestamp(item.updatedAt)} />
                  </dl>

                  <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
                    <button
                      type="button"
                      disabled={openingId !== null}
                      onClick={() => onOpen(item.id)}
                      className="primary-action"
                    >
                      {openingId === item.id ? 'Opening…' : actionLabel(item.status)}
                    </button>
                    <button
                      type="button"
                      disabled={item.status === 'processing' || openingId !== null}
                      onClick={() => {
                        setDeleteError(null)
                        setDeleteTarget(item)
                      }}
                      className="secondary-action text-red-700"
                    >
                      Delete
                    </button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete this local review?"
        description={
          deleteError ??
          `This permanently removes ${deleteTarget?.originalFilename ?? 'the review'} and its locally stored source document. This cannot be undone.`
        }
        confirmLabel="Delete review"
        busy={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => void confirmDelete()}
      />
    </main>
  )
}

function HistoryStatus({ status }: { status: ReviewSummary['status'] }) {
  const tone =
    status === 'approved'
      ? 'bg-emerald-100 text-emerald-800'
      : status === 'rejected' || status === 'failed'
        ? 'bg-red-100 text-red-800'
        : status === 'ready'
          ? 'bg-forest-100 text-forest-800'
          : 'bg-amber-100 text-amber-800'
  return (
    <span className={`rounded-full px-3 py-1 text-xs font-bold uppercase tracking-[0.1em] ${tone}`}>
      {status}
    </span>
  )
}

function HistoryMetric({
  danger = false,
  label,
  value,
}: {
  danger?: boolean
  label: string
  value: string
}) {
  return (
    <div className="rounded-xl bg-stone-50 px-3 py-2.5">
      <dt className="text-[0.68rem] font-semibold uppercase tracking-[0.08em] text-stone-400">{label}</dt>
      <dd className={`mt-1 truncate text-sm font-semibold ${danger ? 'text-red-700' : 'text-stone-800'}`} title={value}>
        {value}
      </dd>
    </div>
  )
}

function actionLabel(status: ReviewSummary['status']): string {
  if (status === 'uploaded') return 'Process'
  if (status === 'failed') return 'Retry'
  if (status === 'ready') return 'Resume review'
  if (status === 'processing') return 'Check status'
  return 'View review'
}

function formatTimestamp(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('en', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}
