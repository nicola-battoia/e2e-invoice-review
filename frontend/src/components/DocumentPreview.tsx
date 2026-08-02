import { useState } from 'react'

interface DocumentPreviewProps {
  contentType: string
  filename: string
  sourceUrl: string
}

export function DocumentPreview({ contentType, filename, sourceUrl }: DocumentPreviewProps) {
  const [previewFailed, setPreviewFailed] = useState(false)

  if (previewFailed) {
    return (
      <div className="flex min-h-96 flex-col items-center justify-center bg-stone-100 px-8 text-center">
        <p className="font-semibold text-stone-800">The browser could not render this preview.</p>
        <a
          href={sourceUrl}
          target="_blank"
          rel="noreferrer"
          className="mt-3 text-sm font-semibold text-forest-700 underline underline-offset-4"
        >
          Open the selected document
        </a>
      </div>
    )
  }

  if (contentType === 'application/pdf') {
    return (
      <object
        data={sourceUrl}
        type="application/pdf"
        aria-label={`Preview of ${filename}`}
        className="h-[34rem] w-full bg-stone-100"
      >
        <div className="flex min-h-96 flex-col items-center justify-center px-8 text-center">
          <p className="font-semibold text-stone-800">PDF preview is unavailable in this browser.</p>
          <a
            href={sourceUrl}
            target="_blank"
            rel="noreferrer"
            className="mt-3 text-sm font-semibold text-forest-700 underline underline-offset-4"
          >
            Open the selected PDF
          </a>
        </div>
      </object>
    )
  }

  return (
    <div className="flex min-h-96 items-center justify-center bg-stone-100 p-5 sm:p-8">
      <img
        src={sourceUrl}
        alt={`Preview of ${filename}`}
        onError={() => setPreviewFailed(true)}
        className="max-h-[32rem] max-w-full rounded-lg object-contain shadow-xl shadow-stone-950/10"
      />
    </div>
  )
}
