import { apiBaseUrl } from './env'
import type {
  AuthSession,
  CorrectionEmailDraft,
  DocumentType,
  EditableLineItem,
  FinancialDocumentExtraction,
  FinancialDocumentType,
  GlAccount,
  GlSuggestion,
  IssueSeverity,
  LineItem,
  Money,
  Review,
  ReviewFieldUpdates,
  ReviewStatus,
  ReviewSummary,
  ReviewUpdateInput,
  ValidationIssue,
} from './types'

let csrfToken: string | null = null
let unauthorizedHandler: (() => void) | null = null

const reviewStatuses: readonly ReviewStatus[] = [
  'uploaded',
  'processing',
  'ready',
  'failed',
  'approved',
  'rejected',
]
const documentTypes: readonly DocumentType[] = ['invoice', 'receipt', 'other']
const financialDocumentTypes: readonly FinancialDocumentType[] = ['invoice', 'receipt']
const issueSeverities: readonly IssueSeverity[] = ['error', 'warning']

export class ApiError extends Error {
  readonly status: number | null

  constructor(status: number | null, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function configureAuthentication(
  token: string | null,
  onUnauthorized: (() => void) | null,
) {
  csrfToken = token
  unauthorizedHandler = onUnauthorized
}

export function getMicrosoftLoginUrl(): string {
  return new URL('/api/auth/microsoft/start', `${apiBaseUrl}/`).toString()
}

export function getSession(): Promise<AuthSession> {
  return requestJson('/api/session', 200, parseAuthSession, { method: 'GET' })
}

export async function logout(): Promise<void> {
  const response = await request('/api/logout', { method: 'POST' })
  if (response.status !== 204) {
    throw new ApiError(
      response.status,
      `The backend returned an unexpected HTTP status (${response.status}).`,
    )
  }
}

export async function uploadReview(file: File): Promise<Review> {
  const form = new FormData()
  form.append('file', file)
  const review = await requestJson('/api/reviews', 201, parseReview, {
    method: 'POST',
    body: form,
  })
  if (review.status !== 'uploaded') {
    throw new ApiError(201, 'The backend uploaded the document but returned an unexpected status.')
  }
  return review
}

export function processReview(reviewId: string): Promise<Review> {
  return requestJson(reviewPath(reviewId, '/process'), 200, parseReview, { method: 'POST' })
}

export function getReview(reviewId: string): Promise<Review> {
  return requestJson(reviewPath(reviewId), 200, parseReview, { method: 'GET' })
}

export function listReviews(): Promise<ReviewSummary[]> {
  return requestJson(
    '/api/reviews',
    200,
    (value) => requireArrayValue(value).map(parseReviewSummary),
    { method: 'GET' },
  )
}

export function listGlAccounts(): Promise<GlAccount[]> {
  return requestJson(
    '/api/gl-accounts',
    200,
    (value) => requireArrayValue(value).map(parseGlAccount),
    { method: 'GET' },
  )
}

export function updateReview(reviewId: string, update: ReviewUpdateInput): Promise<Review> {
  return requestJson(reviewPath(reviewId), 200, parseReview, jsonRequest('PATCH', serializeUpdate(update)))
}

export function approveReview(reviewId: string): Promise<Review> {
  return requestJson(reviewPath(reviewId, '/approve'), 200, parseReview, { method: 'POST' })
}

export function rejectReview(reviewId: string, reason: string): Promise<Review> {
  return requestJson(
    reviewPath(reviewId, '/reject'),
    200,
    parseReview,
    jsonRequest('POST', { reason }),
  )
}

export async function deleteReview(reviewId: string): Promise<void> {
  const response = await request(reviewPath(reviewId), { method: 'DELETE' })
  if (response.status !== 204) {
    throw new ApiError(response.status, `The backend returned an unexpected HTTP status (${response.status}).`)
  }
}

export function draftCorrectionEmail(reviewId: string): Promise<CorrectionEmailDraft> {
  return requestJson(
    reviewPath(reviewId, '/correction-email'),
    200,
    parseCorrectionEmailDraft,
    { method: 'POST' },
  )
}

async function requestJson<Result>(
  path: string,
  expectedStatus: number,
  parser: (value: unknown) => Result,
  init: RequestInit,
): Promise<Result> {
  const response = await request(path, init)
  if (response.status !== expectedStatus) {
    throw new ApiError(response.status, `The backend returned an unexpected HTTP status (${response.status}).`)
  }

  let payload: unknown
  try {
    payload = await response.json()
  } catch {
    throw new ApiError(response.status, 'The backend returned an unreadable response.')
  }

  try {
    return parser(payload)
  } catch {
    throw new ApiError(response.status, 'The backend returned an unexpected response shape.')
  }
}

async function request(path: string, init: RequestInit): Promise<Response> {
  let response: Response
  const method = (init.method ?? 'GET').toUpperCase()
  const headers = new Headers(init.headers)
  if (method === 'POST' || method === 'PATCH' || method === 'DELETE') {
    if (csrfToken === null) throw new ApiError(401, 'Your application session has expired.')
    headers.set('X-CSRF-Token', csrfToken)
  }
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      credentials: 'include',
      headers,
    })
  } catch {
    throw new ApiError(
      null,
      'Could not reach the Invoice Review backend. Check that it is running and try again.',
    )
  }
  if (!response.ok) {
    const message = await readErrorMessage(response)
    if (response.status === 401) unauthorizedHandler?.()
    throw new ApiError(response.status, message)
  }
  return response
}

function jsonRequest(method: 'POST' | 'PATCH', body: unknown): RequestInit {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }
}

function reviewPath(reviewId: string, suffix = ''): string {
  return `/api/reviews/${encodeURIComponent(reviewId)}${suffix}`
}

async function readErrorMessage(response: Response): Promise<string> {
  const fallbackMessages: Partial<Record<number, string>> = {
    401: 'Your application session has expired.',
    403: 'This request is not allowed for the current session.',
    400: 'The backend could not accept this upload.',
    404: 'This review no longer exists.',
    409: 'This action is not available for the review in its current state.',
    413: 'The document is larger than the 4 MB limit.',
    415: 'The document contents are not a supported PDF, PNG, or JPEG.',
    422: 'The backend could not process the supplied values.',
    502: 'A configured Azure provider failed while handling the request.',
  }
  const fallback = fallbackMessages[response.status] ?? `Request failed (${response.status}).`

  try {
    const payload: unknown = await response.json()
    if (!isRecord(payload)) return fallback
    if (typeof payload.detail === 'string' && payload.detail.trim()) return payload.detail
    if (Array.isArray(payload.detail)) {
      const firstMessage = payload.detail.find(
        (item) => isRecord(item) && typeof item.msg === 'string',
      )
      if (isRecord(firstMessage) && typeof firstMessage.msg === 'string') return firstMessage.msg
    }
  } catch {
    // Keep the status-specific fallback for non-JSON error responses.
  }
  return fallback
}

function parseAuthSession(value: unknown): AuthSession {
  const record = requireRecord(value)
  const user = requireRecord(record.user)
  return {
    user: {
      id: requireString(user, 'id'),
      email: requireString(user, 'email'),
      displayName: requireString(user, 'display_name'),
    },
    csrfToken: requireString(record, 'csrf_token'),
    expiresAt: requireString(record, 'expires_at'),
  }
}

function parseReview(value: unknown): Review {
  const record = requireRecord(value)
  return {
    id: requireString(record, 'id'),
    originalFilename: requireString(record, 'original_filename'),
    contentType: requireString(record, 'content_type'),
    sizeBytes: requireNonNegativeNumber(record, 'size_bytes'),
    status: requireEnum(record, 'status', reviewStatuses),
    documentUrl: resolveDocumentUrl(requireString(record, 'document_url')),
    classification: parseClassification(record.classification),
    extraction: parseExtraction(record.extraction),
    modelId: nullableString(record.model_id),
    validationIssues: requireArray(record, 'validation_issues').map(parseValidationIssue),
    glSuggestion: parseNullable(record.gl_suggestion, parseGlSuggestion),
    selectedGlAccount: parseNullable(record.selected_gl_account, parseGlAccount),
    rejectionReason: nullableString(record.rejection_reason),
    processingError: nullableString(record.processing_error),
    approvalBlockers: requireArray(record, 'approval_blockers').map(requireStringValue),
    supplierActionRequired: requireBoolean(record, 'supplier_action_required'),
    createdAt: requireString(record, 'created_at'),
    updatedAt: requireString(record, 'updated_at'),
  }
}

function parseReviewSummary(value: unknown): ReviewSummary {
  const record = requireRecord(value)
  const documentType = record.document_type
  return {
    id: requireString(record, 'id'),
    originalFilename: requireString(record, 'original_filename'),
    contentType: requireString(record, 'content_type'),
    sizeBytes: requireNonNegativeNumber(record, 'size_bytes'),
    status: requireEnum(record, 'status', reviewStatuses),
    documentType:
      documentType === null
        ? null
        : requireEnumValue(documentType, financialDocumentTypes),
    vendorName: nullableString(record.vendor_name),
    invoiceNumber: nullableString(record.invoice_number),
    invoiceTotal: nullableDecimal(record.invoice_total),
    currency: nullableString(record.currency),
    issueCount: requireNonNegativeNumber(record, 'issue_count'),
    errorCount: requireNonNegativeNumber(record, 'error_count'),
    createdAt: requireString(record, 'created_at'),
    updatedAt: requireString(record, 'updated_at'),
  }
}

function parseClassification(value: unknown): { documentType: DocumentType } | null {
  if (value === null) return null
  const record = requireRecord(value)
  return { documentType: requireEnum(record, 'document_type', documentTypes) }
}

function parseExtraction(value: unknown): FinancialDocumentExtraction | null {
  if (value === null) return null
  const record = requireRecord(value)
  const documentType = requireEnum(record, 'document_type', financialDocumentTypes)
  const common = {
    documentType,
    modelId: requireString(record, 'model_id'),
    documentConfidence: requireUnitNumber(record, 'document_confidence'),
    vendorName: parseField(record.vendor_name, requireStringValue),
    vendorVatId: parseField(record.vendor_vat_id, requireStringValue),
    customerName: parseField(record.customer_name, requireStringValue),
    customerVatId: parseField(record.customer_vat_id, requireStringValue),
    invoiceNumber: parseField(record.invoice_number, requireStringValue),
    invoiceDate: parseField(record.invoice_date, requireStringValue),
    dueDate: parseField(record.due_date, requireStringValue),
    purchaseOrder: parseField(record.purchase_order, requireStringValue),
    currency: parseField(record.currency, requireStringValue),
    subtotal: parseField(record.subtotal, parseMoney),
    totalTax: parseField(record.total_tax, parseMoney),
    invoiceTotal: parseField(record.invoice_total, parseMoney),
    lineItems: requireArray(record, 'line_items').map(parseLineItem),
  }
  if (documentType === 'invoice') return { ...common, documentType }
  return {
    ...common,
    documentType,
    merchantAddress: parseField(record.merchant_address, requireStringValue),
    merchantPhoneNumber: parseField(record.merchant_phone_number, requireStringValue),
    transactionTime: parseField(record.transaction_time, requireStringValue),
    receiptType: parseField(record.receipt_type, requireStringValue),
    countryRegion: parseField(record.country_region, requireStringValue),
    tip: parseField(record.tip, parseMoney),
  }
}

function parseLineItem(value: unknown): LineItem {
  const record = requireRecord(value)
  return {
    description: parseField(record.description, requireStringValue),
    quantity: parseField(record.quantity, requireDecimal),
    unit: parseField(record.unit, requireStringValue),
    unitPrice: parseField(record.unit_price, parseMoney),
    totalPrice: parseField(record.total_price, parseMoney),
    productCode: parseField(record.product_code, requireStringValue),
    itemDate: parseField(record.item_date, requireStringValue),
    tax: parseField(record.tax, parseMoney),
  }
}

function parseField<Value>(
  value: unknown,
  valueParser: (input: unknown) => Value,
): { value: Value | null; content: string | null; confidence: number | null; source: string } {
  const record = requireRecord(value)
  const confidence = record.confidence
  if (confidence !== null && (typeof confidence !== 'number' || confidence < 0 || confidence > 1)) {
    throw new TypeError('Invalid extraction confidence.')
  }
  return {
    value: record.value === null ? null : valueParser(record.value),
    content: nullableString(record.content),
    confidence,
    source: requireString(record, 'source'),
  }
}

function parseMoney(value: unknown): Money {
  const record = requireRecord(value)
  return {
    amount: requireDecimal(record.amount),
    currencyCode: nullableString(record.currency_code),
  }
}

function parseValidationIssue(value: unknown): ValidationIssue {
  const record = requireRecord(value)
  return {
    code: requireString(record, 'code'),
    field: nullableString(record.field),
    severity: requireEnum(record, 'severity', issueSeverities),
    message: requireString(record, 'message'),
  }
}

function parseGlAccount(value: unknown): GlAccount {
  const record = requireRecord(value)
  return {
    code: requireString(record, 'code'),
    name: requireString(record, 'name'),
    description: requireString(record, 'description'),
  }
}

function parseGlSuggestion(value: unknown): GlSuggestion {
  const record = requireRecord(value)
  return {
    accountCode: requireString(record, 'account_code'),
    accountName: requireString(record, 'account_name'),
    confidence: requireUnitNumber(record, 'confidence'),
    reasoning: requireString(record, 'reasoning'),
  }
}

function parseCorrectionEmailDraft(value: unknown): CorrectionEmailDraft {
  const record = requireRecord(value)
  return {
    recipientName: requireString(record, 'recipient_name'),
    subject: requireString(record, 'subject'),
    body: requireString(record, 'body'),
  }
}

function serializeUpdate(update: ReviewUpdateInput): Record<string, unknown> {
  const payload: Record<string, unknown> = {}
  if (update.fields !== undefined) payload.fields = serializeFields(update.fields)
  if ('selectedGlAccountCode' in update) {
    payload.selected_gl_account_code = update.selectedGlAccountCode
  }
  return payload
}

function serializeFields(fields: ReviewFieldUpdates): Record<string, unknown> {
  const payload: Record<string, unknown> = {}
  const mappings = [
    ['vendorName', 'vendor_name'],
    ['vendorVatId', 'vendor_vat_id'],
    ['customerName', 'customer_name'],
    ['customerVatId', 'customer_vat_id'],
    ['invoiceNumber', 'invoice_number'],
    ['invoiceDate', 'invoice_date'],
    ['dueDate', 'due_date'],
    ['purchaseOrder', 'purchase_order'],
    ['currency', 'currency'],
    ['subtotal', 'subtotal'],
    ['totalTax', 'total_tax'],
    ['invoiceTotal', 'invoice_total'],
    ['merchantAddress', 'merchant_address'],
    ['merchantPhoneNumber', 'merchant_phone_number'],
    ['transactionTime', 'transaction_time'],
    ['receiptType', 'receipt_type'],
    ['countryRegion', 'country_region'],
    ['tip', 'tip'],
  ] as const
  for (const [clientKey, apiKey] of mappings) {
    if (clientKey in fields) payload[apiKey] = fields[clientKey]
  }
  if ('lineItems' in fields) {
    payload.line_items = fields.lineItems?.map(serializeLineItem) ?? fields.lineItems
  }
  return payload
}

function serializeLineItem(item: EditableLineItem): Record<string, string | null> {
  return {
    description: blankToNull(item.description),
    quantity: blankToNull(item.quantity),
    unit: blankToNull(item.unit),
    unit_price: blankToNull(item.unitPrice),
    total_price: blankToNull(item.totalPrice),
    product_code: blankToNull(item.productCode),
    item_date: blankToNull(item.itemDate),
    tax: blankToNull(item.tax),
  }
}

function blankToNull(value: string): string | null {
  const normalized = value.trim()
  return normalized === '' ? null : normalized
}

function resolveDocumentUrl(value: string): string {
  try {
    return new URL(value, `${apiBaseUrl}/`).toString()
  } catch {
    throw new TypeError('Invalid document URL.')
  }
}

function parseNullable<Result>(
  value: unknown,
  parser: (input: unknown) => Result,
): Result | null {
  return value === null ? null : parser(value)
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function requireRecord(value: unknown): Record<string, unknown> {
  if (!isRecord(value)) throw new TypeError('Expected an object.')
  return value
}

function requireArray(record: Record<string, unknown>, key: string): unknown[] {
  return requireArrayValue(record[key])
}

function requireArrayValue(value: unknown): unknown[] {
  if (!Array.isArray(value)) throw new TypeError('Expected an array.')
  return value
}

function requireString(record: Record<string, unknown>, key: string): string {
  return requireStringValue(record[key])
}

function requireStringValue(value: unknown): string {
  if (typeof value !== 'string') throw new TypeError('Expected a string.')
  return value
}

function nullableString(value: unknown): string | null {
  if (value === null) return null
  return requireStringValue(value)
}

function requireBoolean(record: Record<string, unknown>, key: string): boolean {
  const value = record[key]
  if (typeof value !== 'boolean') throw new TypeError(`Expected ${key} to be a boolean.`)
  return value
}

function requireNonNegativeNumber(record: Record<string, unknown>, key: string): number {
  const value = record[key]
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) {
    throw new TypeError(`Expected ${key} to be a non-negative number.`)
  }
  return value
}

function requireUnitNumber(record: Record<string, unknown>, key: string): number {
  const value = requireNonNegativeNumber(record, key)
  if (value > 1) throw new TypeError(`Expected ${key} to be at most one.`)
  return value
}

function requireDecimal(value: unknown): string {
  if (typeof value === 'string' && value.trim() !== '') return value
  if (typeof value === 'number' && Number.isFinite(value)) return String(value)
  throw new TypeError('Expected a decimal value.')
}

function nullableDecimal(value: unknown): string | null {
  return value === null ? null : requireDecimal(value)
}

function requireEnum<Value extends string>(
  record: Record<string, unknown>,
  key: string,
  values: readonly Value[],
): Value {
  return requireEnumValue(record[key], values)
}

function requireEnumValue<Value extends string>(value: unknown, values: readonly Value[]): Value {
  if (typeof value !== 'string' || !values.includes(value as Value)) {
    throw new TypeError('Expected a supported value.')
  }
  return value as Value
}
