import { DocumentPreview } from './DocumentPreview'
import { FileDropzone } from './FileDropzone'
import { fileFormat, formatFileSize, isPdf } from '../lib/files'

export type WelcomePhase = 'idle' | 'selected' | 'uploading' | 'error'

interface WelcomeUploadScreenProps {
  phase: WelcomePhase
  file: File | null
  previewUrl: string | null
  notice: string | null
  error: { message: string; status: number | null } | null
  onFile: (file: File) => void
  onAnalyze: () => void
  onRetry: () => void
}

const pipelineSteps = [
  ['01', 'Classify document', 'Recognize an invoice or paid receipt.'],
  ['02', 'Extract financial data', 'Read normalized fields and source evidence.'],
  ['03', 'Validate policy', 'Check VAT, totals, and Northstar requirements.'],
  ['04', 'Suggest a GL account', 'Prepare a catalog-backed expense choice.'],
]

export function WelcomeUploadScreen({
  phase,
  file,
  previewUrl,
  notice,
  error,
  onFile,
  onAnalyze,
  onRetry,
}: WelcomeUploadScreenProps) {
  const uploading = phase === 'uploading'

  return (
    <main className="px-4 py-5 sm:px-6 sm:py-8 lg:px-8">
      <div className="mx-auto max-w-7xl overflow-hidden rounded-[1.75rem] border border-white/70 bg-white/80 shadow-2xl shadow-stone-900/10 backdrop-blur">
        <div className="grid lg:grid-cols-[0.76fr_1.24fr]">
          <section className="relative overflow-hidden bg-forest-950 px-6 py-10 text-white sm:px-10 sm:py-12 lg:min-h-[720px] lg:px-12 lg:py-16">
            <div className="absolute -right-28 -top-28 h-72 w-72 rounded-full border border-white/10" />
            <div className="absolute -right-12 -top-12 h-40 w-40 rounded-full bg-coral-500/20 blur-2xl" />
            <div className="relative">
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-mint-300">
                Invoice intake
              </p>
              <h1 className="mt-5 max-w-xl text-4xl font-semibold leading-[1.05] tracking-[-0.04em] sm:text-5xl lg:text-[3.4rem]">
                Turn incoming documents into review-ready records.
              </h1>
              <p className="mt-6 max-w-lg text-base leading-7 text-forest-100">
                Upload a multilingual invoice or receipt. Northstar’s pipeline prepares the
                evidence, flags policy issues, and suggests where the cost belongs.
              </p>

              <ol className="mt-10 space-y-1">
                {pipelineSteps.map(([number, title, description]) => (
                  <li
                    key={number}
                    className="grid grid-cols-[2.5rem_1fr] gap-3 border-t border-white/10 py-4 first:border-t-0"
                  >
                    <span className="pt-0.5 font-mono text-xs text-mint-300">{number}</span>
                    <span>
                      <span className="block text-sm font-semibold text-white">{title}</span>
                      <span className="mt-1 block text-sm leading-5 text-forest-200">
                        {description}
                      </span>
                    </span>
                  </li>
                ))}
              </ol>

              <div className="mt-10 rounded-2xl border border-white/10 bg-white/[0.06] p-4">
                <p className="text-sm leading-6 text-forest-100">
                  Your file stays in this browser until you select{' '}
                  <strong>Analyze document</strong>. Uploads are stored only by the local backend.
                </p>
              </div>
            </div>
          </section>

          <section className="flex min-w-0 flex-col justify-center bg-canvas px-4 py-6 sm:px-8 sm:py-10 lg:px-12">
            <div className="mx-auto w-full max-w-3xl">
              <div className="mb-5">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-coral-600">
                  New review
                </p>
                <h2 className="mt-2 text-2xl font-semibold tracking-tight text-stone-950 sm:text-3xl">
                  Choose a financial document
                </h2>
                <p className="mt-2 text-sm leading-6 text-stone-600">
                  One PDF or image, up to 4 MB. You will confirm the file before any analysis begins.
                </p>
              </div>

              {notice !== null && (
                <div role="status" className="mb-5 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
                  {notice}
                </div>
              )}

              <div className="overflow-hidden rounded-3xl border border-stone-200 bg-white shadow-xl shadow-stone-900/[0.06]">
                {file === null || previewUrl === null ? (
                  <div className="p-4 sm:p-6">
                    <FileDropzone disabled={uploading} onFile={onFile} />
                    {error !== null && <ErrorNotice error={error} />}
                  </div>
                ) : (
                  <>
                    <div className="border-b border-stone-200">
                      <DocumentPreview
                        key={`${file.name}-${file.lastModified}`}
                        contentType={isPdf(file) ? 'application/pdf' : file.type}
                        filename={file.name}
                        sourceUrl={previewUrl}
                      />
                    </div>
                    <div className="p-6 sm:p-8">
                      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                        <div className="min-w-0">
                          <p className="text-xs font-bold uppercase tracking-[0.14em] text-stone-500">
                            Selected document
                          </p>
                          <p className="mt-2 break-all font-semibold text-stone-950">{file.name}</p>
                          <p className="mt-1 text-sm text-stone-500">
                            {fileFormat(file)} · {formatFileSize(file.size)}
                          </p>
                        </div>
                        <span className="w-fit shrink-0 rounded-full bg-forest-50 px-3 py-1 text-xs font-semibold text-forest-700">
                          Local preview
                        </span>
                      </div>

                      {error !== null && <ErrorNotice error={error} />}

                      {uploading ? (
                        <div aria-live="polite" aria-busy="true" className="mt-6 flex items-center gap-3 rounded-2xl bg-forest-50 p-4 text-sm text-forest-900">
                          <span className="h-5 w-5 animate-spin rounded-full border-2 border-forest-200 border-t-forest-700" />
                          Validating and storing the upload locally. No Azure provider is called yet.
                        </div>
                      ) : (
                        <div className="mt-6 grid gap-3 border-t border-stone-200 pt-6 sm:grid-cols-2">
                          <FileDropzone compact onFile={onFile} />
                          <button
                            type="button"
                            onClick={phase === 'error' ? onRetry : onAnalyze}
                            className="inline-flex items-center justify-center rounded-xl bg-coral-500 px-5 py-3 text-sm font-bold text-white shadow-lg shadow-coral-500/20 transition hover:bg-coral-600 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-coral-600"
                          >
                            {phase === 'error' ? 'Retry upload' : 'Analyze document'}
                          </button>
                        </div>
                      )}
                    </div>
                  </>
                )}
              </div>

              <p className="mt-4 text-center text-xs leading-5 text-stone-500">
                Supported: PDF, PNG, JPG, and JPEG · Maximum 4 MB · No live VAT registration lookup
              </p>
            </div>
          </section>
        </div>
      </div>
    </main>
  )
}

function ErrorNotice({ error }: { error: { message: string; status: number | null } }) {
  return (
    <div role="alert" className="mt-5 rounded-2xl border border-red-200 bg-red-50 p-4 text-red-900">
      <p className="text-sm font-semibold">
        {error.status === null ? 'Backend unavailable' : `Request failed · ${error.status}`}
      </p>
      <p className="mt-1 text-sm leading-6 text-red-800">{error.message}</p>
      <p className="mt-2 text-xs leading-5 text-red-700">
        The selected file remains available in this browser, so retrying will not lose it.
      </p>
    </div>
  )
}
