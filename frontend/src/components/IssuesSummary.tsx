import type { ValidationIssue } from '../lib/types'

interface IssuesSummaryProps {
  issues: ValidationIssue[]
}

export function IssuesSummary({ issues }: IssuesSummaryProps) {
  const sorted = [...issues].sort((left, right) => {
    if (left.severity === right.severity) return 0
    return left.severity === 'error' ? -1 : 1
  })
  const errorCount = issues.filter((issue) => issue.severity === 'error').length
  const warningCount = issues.length - errorCount

  return (
    <section aria-labelledby="issues-heading" className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.14em] text-stone-500">
            Deterministic review
          </p>
          <h2 id="issues-heading" className="mt-1 text-xl font-semibold text-stone-950">
            Validation issues
          </h2>
        </div>
        <div className="flex gap-2" aria-label={`${errorCount} errors and ${warningCount} warnings`}>
          <CountBadge tone="error" count={errorCount} label="errors" />
          <CountBadge tone="warning" count={warningCount} label="warnings" />
        </div>
      </div>

      {sorted.length === 0 ? (
        <div className="mt-5 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          No VAT, total, or Northstar policy issues were found.
        </div>
      ) : (
        <ul className="mt-5 space-y-3">
          {sorted.map((issue, index) => (
            <li
              key={`${issue.code}-${issue.field ?? 'document'}-${index}`}
              className={`rounded-2xl border p-4 ${
                issue.severity === 'error'
                  ? 'border-red-200 bg-red-50'
                  : 'border-amber-200 bg-amber-50'
              }`}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`rounded-full px-2.5 py-1 text-[0.68rem] font-bold uppercase tracking-[0.12em] ${
                    issue.severity === 'error'
                      ? 'bg-red-100 text-red-800'
                      : 'bg-amber-100 text-amber-800'
                  }`}
                >
                  {issue.severity}
                </span>
                <code className="text-xs text-stone-500">{issue.code}</code>
                {issue.field !== null && (
                  <a
                    href={`#field-${issue.field}`}
                    className="text-xs font-semibold text-forest-700 underline decoration-forest-300 underline-offset-4"
                  >
                    {issue.field.replaceAll('_', ' ')}
                  </a>
                )}
              </div>
              <p className="mt-2 text-sm leading-6 text-stone-800">{issue.message}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function CountBadge({
  count,
  label,
  tone,
}: {
  count: number
  label: string
  tone: 'error' | 'warning'
}) {
  return (
    <span
      className={`rounded-full px-3 py-1.5 text-xs font-bold ${
        tone === 'error' ? 'bg-red-100 text-red-800' : 'bg-amber-100 text-amber-800'
      }`}
    >
      {count} {label}
    </span>
  )
}
