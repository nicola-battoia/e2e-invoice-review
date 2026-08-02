import { useState } from 'react'

import { CorrectionEmailDialog, RejectDialog } from './Dialogs'
import { DocumentPreview } from './DocumentPreview'
import { IssuesSummary } from './IssuesSummary'
import { ReviewForm } from './ReviewForm'
import {
  buildReviewUpdate,
  createReviewForm,
  hasReviewChanges,
  missingRequiredFields,
} from '../lib/reviewForm'
import type { CorrectionEmailDraft, GlAccount, Review, ReviewUpdateInput } from '../lib/types'

interface ReviewScreenProps {
  review: Review
  glAccounts: GlAccount[]
  glLoading: boolean
  glError: string | null
  busy: boolean
  actionError: string | null
  onAccept: (update: ReviewUpdateInput) => void
  onReject: (reason: string) => void
  onDraftEmail: () => Promise<CorrectionEmailDraft>
  onReloadGl: () => void
  onNewReview: () => void
  onHistory: () => void
}

const percentFormatter = new Intl.NumberFormat('en', {
  style: 'percent',
  maximumFractionDigits: 0,
})

export function ReviewScreen({
  actionError,
  busy,
  glAccounts,
  glError,
  glLoading,
  onAccept,
  onDraftEmail,
  onHistory,
  onNewReview,
  onReject,
  onReloadGl,
  review,
}: ReviewScreenProps) {
  if (review.extraction === null) throw new Error('A review screen requires extracted fields.')

  const [form, setForm] = useState(() => createReviewForm(review))
  const [rejectOpen, setRejectOpen] = useState(false)
  const [emailOpen, setEmailOpen] = useState(false)
  const [emailLoading, setEmailLoading] = useState(false)
  const [emailDraft, setEmailDraft] = useState<CorrectionEmailDraft | null>(null)
  const [emailError, setEmailError] = useState<string | null>(null)
  const readOnly = review.status === 'approved' || review.status === 'rejected'
  const changed = !readOnly && hasReviewChanges(review, form)
  const missing = missingRequiredFields(review.extraction, form)
  const hasServerErrors = review.validationIssues.some((issue) => issue.severity === 'error')
  const canAccept =
    review.status === 'ready' &&
    !busy &&
    missing.length === 0 &&
    form.selectedGlAccountCode !== '' &&
    (changed || !hasServerErrors)

  async function generateEmail() {
    setEmailOpen(true)
    setEmailLoading(true)
    setEmailDraft(null)
    setEmailError(null)
    try {
      setEmailDraft(await onDraftEmail())
    } catch (reason: unknown) {
      setEmailError(reason instanceof Error ? reason.message : 'The draft could not be generated.')
    } finally {
      setEmailLoading(false)
    }
  }

  const documentLabel = review.extraction.documentType === 'invoice' ? 'Invoice' : 'Receipt'

  return (
    <main className="px-4 py-5 sm:px-6 sm:py-8 lg:px-8">
      <div className="mx-auto max-w-[96rem]">
        <section className="rounded-[1.75rem] border border-white/70 bg-white/90 p-5 shadow-xl shadow-stone-900/[0.07] sm:p-7">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={review.status} />
                <span className="rounded-full bg-stone-100 px-3 py-1 text-xs font-bold uppercase tracking-[0.1em] text-stone-600">
                  {documentLabel}
                </span>
                <span className="rounded-full bg-stone-100 px-3 py-1 text-xs font-semibold text-stone-600">
                  {percentFormatter.format(review.extraction.documentConfidence)} document confidence
                </span>
              </div>
              <h1 className="mt-4 text-3xl font-semibold tracking-tight text-stone-950 sm:text-4xl">
                {readOnly
                  ? review.status === 'approved'
                    ? 'Review accepted'
                    : 'Review rejected'
                  : 'Review extracted evidence'}
              </h1>
              <p className="mt-2 break-all text-sm text-stone-500">{review.originalFilename}</p>
              <p className="mt-2 text-xs text-stone-400">
                Updated {formatTimestamp(review.updatedAt)} · Model {review.modelId ?? review.extraction.modelId}
              </p>
            </div>

            {readOnly && (
              <div className="flex flex-col gap-3 sm:flex-row">
                <button type="button" onClick={onNewReview} className="primary-action">
                  New review
                </button>
                <button type="button" onClick={onHistory} className="secondary-action">
                  View history
                </button>
              </div>
            )}
          </div>

          {review.status === 'approved' && (
            <div className="mt-6 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm leading-6 text-emerald-900">
              This review is accepted and read-only. Its reviewer-selected GL account and final
              normalized fields are preserved in local history.
            </div>
          )}
          {review.status === 'rejected' && (
            <div className="mt-6 rounded-2xl border border-red-200 bg-red-50 p-4 text-sm leading-6 text-red-900">
              <strong>Rejection reason:</strong> {review.rejectionReason ?? 'No reason was stored.'}
            </div>
          )}
        </section>

        <div className="mt-6 grid items-start gap-6 xl:grid-cols-[minmax(22rem,0.72fr)_minmax(0,1.28fr)]">
          <aside className="overflow-hidden rounded-3xl border border-stone-200 bg-white shadow-sm xl:sticky xl:top-24">
            <div className="border-b border-stone-200 px-5 py-4">
              <p className="text-sm font-semibold text-stone-900">Source document</p>
              <p className="mt-1 text-xs text-stone-500">Compare each value with the original.</p>
            </div>
            <DocumentPreview
              key={review.documentUrl}
              contentType={review.contentType}
              filename={review.originalFilename}
              sourceUrl={review.documentUrl}
            />
          </aside>

          <div className="min-w-0 space-y-6">
            <IssuesSummary issues={review.validationIssues} />
            <ReviewForm
              extraction={review.extraction}
              form={form}
              issues={review.validationIssues}
              readOnly={readOnly}
              onChange={setForm}
            />
            <GlReview
              accounts={glAccounts}
              formCode={form.selectedGlAccountCode}
              loading={glLoading}
              error={glError}
              readOnly={readOnly}
              review={review}
              onChange={(selectedGlAccountCode) => setForm({ ...form, selectedGlAccountCode })}
              onReload={onReloadGl}
            />

            {actionError !== null && (
              <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm leading-6 text-red-800">
                {actionError}
              </div>
            )}

            {!readOnly && (
              <section className="rounded-3xl border border-stone-200 bg-white p-5 shadow-lg shadow-stone-900/[0.05] sm:p-6">
                <div className="flex flex-col gap-5 xl:flex-row xl:items-end xl:justify-between">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-[0.14em] text-stone-500">
                      Reviewer decision
                    </p>
                    <h2 className="mt-1 text-xl font-semibold text-stone-950">Accept or reject</h2>
                    <p className="mt-2 max-w-2xl text-sm leading-6 text-stone-600">
                      Accept saves only changed fields and your GL choice, revalidates them, then
                      approves only if the backend reports no blockers. Warnings do not block approval.
                    </p>
                    {missing.length > 0 && (
                      <p className="mt-2 text-xs leading-5 text-amber-700">
                        Complete required fields: {missing.join(', ')}.
                      </p>
                    )}
                    {!changed && hasServerErrors && (
                      <p className="mt-2 text-xs leading-5 text-amber-700">
                        Correct at least one field before resubmitting this review.
                      </p>
                    )}
                  </div>
                  <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap xl:justify-end">
                    {review.supplierActionRequired && !changed && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void generateEmail()}
                        className="secondary-action"
                      >
                        Generate correction email
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => setRejectOpen(true)}
                      className="danger-action"
                    >
                      Reject
                    </button>
                    <button
                      type="button"
                      disabled={!canAccept}
                      onClick={() => onAccept(buildReviewUpdate(review, form))}
                      className="primary-action"
                    >
                      {busy ? 'Saving and validating…' : 'Accept'}
                    </button>
                  </div>
                </div>
              </section>
            )}
          </div>
        </div>
      </div>

      <RejectDialog
        open={rejectOpen}
        busy={busy}
        error={rejectOpen ? actionError : null}
        onCancel={() => setRejectOpen(false)}
        onReject={onReject}
      />
      <CorrectionEmailDialog
        open={emailOpen}
        loading={emailLoading}
        draft={emailDraft}
        error={emailError}
        onClose={() => setEmailOpen(false)}
      />
    </main>
  )
}

function GlReview({
  accounts,
  error,
  formCode,
  loading,
  onChange,
  onReload,
  readOnly,
  review,
}: {
  accounts: GlAccount[]
  error: string | null
  formCode: string
  loading: boolean
  onChange: (code: string) => void
  onReload: () => void
  readOnly: boolean
  review: Review
}) {
  const suggestion = review.glSuggestion
  return (
    <section id="field-selected_gl_account" className="scroll-mt-24 rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6">
      <p className="text-xs font-bold uppercase tracking-[0.14em] text-stone-500">
        Expense categorization
      </p>
      <h2 className="mt-1 text-xl font-semibold text-stone-950">General ledger account</h2>

      {suggestion !== null && (
        <div className="mt-5 rounded-2xl border border-forest-200 bg-forest-50 p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.12em] text-forest-700">
                Model suggestion
              </p>
              <p className="mt-1 font-semibold text-stone-950">
                {suggestion.accountCode} · {suggestion.accountName}
              </p>
            </div>
            <span className="rounded-full bg-white px-3 py-1 text-xs font-bold text-forest-700">
              {percentFormatter.format(suggestion.confidence)} confidence
            </span>
          </div>
          <p className="mt-3 text-sm leading-6 text-stone-600">{suggestion.reasoning}</p>
          {!readOnly && formCode !== suggestion.accountCode && (
            <button
              type="button"
              onClick={() => onChange(suggestion.accountCode)}
              className="mt-3 text-sm font-semibold text-forest-700 underline underline-offset-4"
            >
              Select this suggestion
            </button>
          )}
        </div>
      )}

      <label htmlFor="gl-account" className="mt-5 block text-sm font-semibold text-stone-800">
        Reviewer-selected account <span className="text-coral-600">*</span>
      </label>
      <select
        id="gl-account"
        value={formCode}
        required
        disabled={readOnly || loading}
        onChange={(event) => onChange(event.currentTarget.value)}
        className="review-input mt-2 border-stone-300 bg-white"
      >
        <option value="">{loading ? 'Loading catalog…' : 'Choose a Northstar GL account'}</option>
        {accounts.map((account) => (
          <option key={account.code} value={account.code}>
            {account.code} · {account.name}
          </option>
        ))}
      </select>
      {formCode !== '' && (
        <p className="mt-2 text-xs leading-5 text-stone-500">
          {accounts.find((account) => account.code === formCode)?.description ??
            review.selectedGlAccount?.description ??
            'Reviewer-owned account selection.'}
        </p>
      )}
      {error !== null && (
        <div role="alert" className="mt-3 text-sm text-red-700">
          {error}{' '}
          <button type="button" onClick={onReload} className="font-semibold underline underline-offset-4">
            Retry catalog
          </button>
        </div>
      )}
    </section>
  )
}

function StatusBadge({ status }: { status: Review['status'] }) {
  const tone =
    status === 'approved'
      ? 'bg-emerald-100 text-emerald-800'
      : status === 'rejected'
        ? 'bg-red-100 text-red-800'
        : 'bg-coral-50 text-coral-600'
  return (
    <span className={`rounded-full px-3 py-1 text-xs font-bold uppercase tracking-[0.12em] ${tone}`}>
      {status}
    </span>
  )
}

function formatTimestamp(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('en', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date)
}
