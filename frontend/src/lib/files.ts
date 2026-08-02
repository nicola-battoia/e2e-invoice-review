export const maxUploadBytes = 4 * 1024 * 1024
export const acceptedFileTypes =
  '.pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg'

const supportedExtensions = new Set(['.pdf', '.png', '.jpg', '.jpeg'])
const supportedMimeTypes = new Set(['application/pdf', 'image/png', 'image/jpeg'])

export function validateDocumentFile(file: File): string | null {
  const extension = fileExtension(file.name)
  if (!supportedExtensions.has(extension)) {
    return 'Choose a PDF, PNG, JPG, or JPEG document.'
  }
  if (file.type && !supportedMimeTypes.has(file.type.toLowerCase())) {
    return 'The selected file does not report a supported PDF, PNG, or JPEG format.'
  }
  if (file.size === 0) {
    return 'The selected document is empty.'
  }
  if (file.size > maxUploadBytes) {
    return 'The selected document is larger than the 4 MB limit.'
  }
  return null
}

export function fileFormat(file: File): 'PDF' | 'PNG' | 'JPEG' {
  const extension = fileExtension(file.name)
  if (extension === '.pdf') return 'PDF'
  if (extension === '.png') return 'PNG'
  return 'JPEG'
}

export function isPdf(file: File): boolean {
  return file.type.toLowerCase() === 'application/pdf' || fileExtension(file.name) === '.pdf'
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  const kilobytes = bytes / 1024
  if (kilobytes < 1024) return `${kilobytes.toFixed(kilobytes < 10 ? 1 : 0)} KB`
  return `${(kilobytes / 1024).toFixed(1)} MB`
}

function fileExtension(filename: string): string {
  const dotIndex = filename.lastIndexOf('.')
  return dotIndex >= 0 ? filename.slice(dotIndex).toLowerCase() : ''
}
