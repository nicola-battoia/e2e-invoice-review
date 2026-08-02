import { DocumentPreview } from './DocumentPreview'
import { formatFileSize } from '../lib/files'
import type { Review } from '../lib/types'

interface ProcessingStatusProps {
  review: Review
  running: boolean
  activeStage: number
  error: { message: string; status: number | null } | null
  onProcess: () => void
  onRefresh: () => void
  onNewReview: () => void
}

const stages = [
  ['Classify document', 'Recognize an invoice, a paid receipt, or an unsupported document.'],
  ['Extract financial data', 'Read normalized fields and source evidence from the selected model.'],
  ['Validate VAT, totals, and Northstar policy', 'Apply deterministic document-specific checks.'],
  ['Suggest a GL account', 'Choose one candidate from the fixed Northstar catalog.'],
]

export function ProcessingStatus({
  review,
  running,
  activeStage,
  error,
  onProcess,
  onRefresh,
  onNewReview,
}: ProcessingStatusProps) {
  const failed = !running && (review.status === 'failed' || error !== null)
  const uploaded = review.status === 'uploaded' && !running
  const staleProcessing = review.status === 'processing' && !running

  return (
    <main className="px-4 py-5 sm:px-6 sm:py-8 lg:px-8">
      <div className="mx-auto grid max-w-[96rem] overflow-hidden rounded-[1.75rem] border border-white/70 bg-white shadow-2xl shadow-stone-900/10 lg:grid-cols-[minmax(0,1.05fr)_minmax(28rem,0.95fr)]">
        <section className="min-w-0 border-b border-stone-200 bg-stone-100 lg:border-b-0 lg:border-r">
          <div className="flex items-center justify-between gap-4 border-b border-stone-200 bg-white px-5 py-4 sm:px-7">
            <div className="min-w-0">
              <p className="truncate font-semibold text-stone-950">{review.originalFilename}</p>
              <p className="mt-1 text-xs text-stone-500">
                {formatFileSize(review.sizeBytes)} · Stored locally
              </p>
            </div>
            <span className="rounded-full bg-stone-100 px-3 py-1 text-xs font-bold uppercase tracking-[0.12em] text-stone-600">
              {running ? 'processing' : review.status}
            </span>
          </div>
          <DocumentPreview
            key={review.documentUrl}
            contentType={review.contentType}
            filename={review.originalFilename}
            sourceUrl={review.documentUrl}
          />
        </section>

        <section className="flex min-h-[42rem] flex-col justify-center bg-canvas px-6 py-10 sm:px-10 lg:px-12">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-coral-600">
              {running ? 'Estimated progress' : 'Review pipeline'}
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-stone-950">
              {running
                ? 'Preparing your review'
                : failed
                  ? 'Analysis needs attention'
                  : staleProcessing
                    ? 'Processing status'
                    : 'Your upload is ready'}
            </h1>
            <p className="mt-3 text-sm leading-6 text-stone-600">
              {running
                ? 'These stages are time-based estimates while one synchronous backend request remains open. A completed response is shown immediately.'
                : failed
                  ? 'The uploaded review ID and source document were preserved, so a provider failure can be retried without creating another upload.'
                  : staleProcessing
                    ? 'This review was last seen while its synchronous request was running. Refresh to inspect its current backend state.'
                    : 'Starting the pipeline makes two Azure OpenAI calls and one Document Intelligence analysis.'}
            </p>
          </div>

          <ol className="mt-8 space-y-3" aria-label="Document processing stages">
            {stages.map(([title, detail], index) => (
              <StageRow
                key={title}
                index={index}
                title={title}
                detail={detail}
                active={running && index === activeStage}
                estimatedComplete={running && index < activeStage}
              />
            ))}
          </ol>

          {failed && (
            <div role="alert" className="mt-6 rounded-2xl border border-red-200 bg-red-50 p-4 text-red-900">
              <p className="text-sm font-semibold">
                {error?.status === null ? 'Backend unavailable' : 'Processing failed'}
              </p>
              <p className="mt-1 text-sm leading-6">
                {error?.message ?? review.processingError ?? 'The review could not be processed.'}
              </p>
            </div>
          )}

          {!running && (
            <div className="mt-7 flex flex-col gap-3 border-t border-stone-200 pt-6 sm:flex-row">
              {staleProcessing ? (
                <button type="button" onClick={onRefresh} className="primary-action">
                  Refresh status
                </button>
              ) : (
                <button type="button" onClick={onProcess} className="primary-action">
                  {failed ? 'Retry analysis' : uploaded ? 'Start processing' : 'Process review'}
                </button>
              )}
              <button type="button" onClick={onNewReview} className="secondary-action">
                Choose another document
              </button>
            </div>
          )}
        </section>
      </div>
    </main>
  )
}

function StageRow({
  active,
  detail,
  estimatedComplete,
  index,
  title,
}: {
  active: boolean
  detail: string
  estimatedComplete: boolean
  index: number
  title: string
}) {
  return (
    <li
      className={`flex gap-4 rounded-2xl border px-4 py-4 transition ${
        active
          ? 'border-coral-200 bg-coral-50 shadow-sm'
          : estimatedComplete
            ? 'border-forest-200 bg-forest-50'
            : 'border-stone-200 bg-white'
      }`}
    >
      <span
        className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
          active
            ? 'bg-coral-500 text-white'
            : estimatedComplete
              ? 'bg-forest-700 text-white'
              : 'bg-stone-100 text-stone-400'
        }`}
      >
        {estimatedComplete ? '✓' : index + 1}
      </span>
      <span>
        <span className="block text-sm font-semibold text-stone-950">{title}</span>
        <span className="mt-1 block text-xs leading-5 text-stone-500">{detail}</span>
      </span>
    </li>
  )
}
