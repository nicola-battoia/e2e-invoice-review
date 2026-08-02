import { useRef, useState } from 'react'

import { acceptedFileTypes, validateDocumentFile } from '../lib/files'

interface FileDropzoneProps {
  compact?: boolean
  disabled?: boolean
  onFile: (file: File) => void
}

export function FileDropzone({ compact = false, disabled = false, onFile }: FileDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragActive, setDragActive] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function choose(files: FileList | null) {
    if (disabled || files === null || files.length === 0) return
    if (files.length !== 1) {
      setError('Choose one document at a time.')
      return
    }

    const file = files[0]
    const validationError = validateDocumentFile(file)
    if (validationError !== null) {
      setError(validationError)
      return
    }

    setError(null)
    onFile(file)
  }

  function openPicker() {
    if (inputRef.current === null) return
    inputRef.current.value = ''
    inputRef.current.click()
  }

  return (
    <div>
      <button
        type="button"
        disabled={disabled}
        aria-describedby={error ? 'file-selection-error' : undefined}
        onClick={openPicker}
        onDragEnter={(event) => {
          event.preventDefault()
          if (!disabled) setDragActive(true)
        }}
        onDragOver={(event) => {
          event.preventDefault()
          if (!disabled) event.dataTransfer.dropEffect = 'copy'
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
            setDragActive(false)
          }
        }}
        onDrop={(event) => {
          event.preventDefault()
          setDragActive(false)
          choose(event.dataTransfer.files)
        }}
        className={
          compact
            ? 'inline-flex w-full items-center justify-center gap-2 rounded-xl border border-stone-300 bg-white px-4 py-3 text-sm font-semibold text-stone-700 transition hover:border-forest-600 hover:text-forest-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-forest-700 disabled:cursor-not-allowed disabled:opacity-50'
            : `group flex min-h-72 w-full flex-col items-center justify-center rounded-2xl border-2 border-dashed px-7 py-12 text-center transition focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-forest-700 disabled:cursor-not-allowed disabled:opacity-50 ${
                dragActive
                  ? 'border-coral-500 bg-coral-50'
                  : 'border-stone-300 bg-stone-50/70 hover:border-forest-500 hover:bg-white'
              }`
        }
      >
        {compact ? (
          <>
            <PlusIcon />
            Choose a different file
          </>
        ) : (
          <>
            <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-forest-900 text-white shadow-lg shadow-forest-900/15 transition group-hover:-translate-y-0.5">
              <UploadIcon />
            </span>
            <span className="mt-6 text-lg font-semibold text-stone-950">
              Drop an invoice or receipt here
            </span>
            <span className="mt-2 max-w-sm text-sm leading-6 text-stone-500">
              Or click to browse. Choose one PDF, PNG, JPG, or JPEG up to 4 MB.
            </span>
            <span className="mt-5 rounded-full border border-stone-200 bg-white px-3 py-1 text-xs font-semibold uppercase tracking-[0.12em] text-stone-500">
              One document at a time
            </span>
          </>
        )}
      </button>

      <input
        ref={inputRef}
        className="hidden"
        type="file"
        accept={acceptedFileTypes}
        aria-hidden="true"
        tabIndex={-1}
        disabled={disabled}
        onChange={(event) => choose(event.currentTarget.files)}
      />

      {error !== null && (
        <p
          id="file-selection-error"
          role="alert"
          className="mt-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          {error}
        </p>
      )}
    </div>
  )
}

function UploadIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="h-6 w-6" fill="none">
      <path
        d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function PlusIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" className="h-4 w-4" fill="none">
      <path d="M10 4v12M4 10h12" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}
