const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL

if (typeof configuredApiBaseUrl !== 'string' || configuredApiBaseUrl.trim() === '') {
  throw new Error('VITE_API_BASE_URL is required and must contain the backend URL.')
}

function normalizeApiBaseUrl(value: string): string {
  let parsed: URL

  try {
    parsed = new URL(value.trim())
  } catch {
    throw new Error('VITE_API_BASE_URL must be a valid HTTP or HTTPS URL.')
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error('VITE_API_BASE_URL must use HTTP or HTTPS.')
  }
  if (parsed.username || parsed.password || parsed.search || parsed.hash) {
    throw new Error('VITE_API_BASE_URL cannot contain credentials, a query, or a fragment.')
  }

  const path = parsed.pathname === '/' ? '' : parsed.pathname.replace(/\/+$/, '')
  return `${parsed.origin}${path}`
}

export const apiBaseUrl = normalizeApiBaseUrl(configuredApiBaseUrl)
