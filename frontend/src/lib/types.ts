export type ReviewStatus =
  | 'uploaded'
  | 'processing'
  | 'ready'
  | 'failed'
  | 'approved'
  | 'rejected'

export type DocumentType = 'invoice' | 'receipt' | 'other'
export type FinancialDocumentType = Exclude<DocumentType, 'other'>
export type IssueSeverity = 'error' | 'warning'

export interface CurrentUser {
  id: string
  email: string
  displayName: string
}

export interface AuthSession {
  user: CurrentUser
  csrfToken: string
  expiresAt: string
}

export interface ValidationIssue {
  code: string
  field: string | null
  severity: IssueSeverity
  message: string
}

export interface ExtractionField<Value> {
  value: Value | null
  content: string | null
  confidence: number | null
  source: string
}

export interface Money {
  amount: string
  currencyCode: string | null
}

export interface LineItem {
  description: ExtractionField<string>
  quantity: ExtractionField<string>
  unit: ExtractionField<string>
  unitPrice: ExtractionField<Money>
  totalPrice: ExtractionField<Money>
  productCode: ExtractionField<string>
  itemDate: ExtractionField<string>
  tax: ExtractionField<Money>
}

interface CommonExtraction {
  documentType: FinancialDocumentType
  modelId: string
  documentConfidence: number
  vendorName: ExtractionField<string>
  vendorVatId: ExtractionField<string>
  customerName: ExtractionField<string>
  customerVatId: ExtractionField<string>
  invoiceNumber: ExtractionField<string>
  invoiceDate: ExtractionField<string>
  dueDate: ExtractionField<string>
  purchaseOrder: ExtractionField<string>
  currency: ExtractionField<string>
  subtotal: ExtractionField<Money>
  totalTax: ExtractionField<Money>
  invoiceTotal: ExtractionField<Money>
  lineItems: LineItem[]
}

export interface InvoiceExtraction extends CommonExtraction {
  documentType: 'invoice'
}

export interface ReceiptExtraction extends CommonExtraction {
  documentType: 'receipt'
  merchantAddress: ExtractionField<string>
  merchantPhoneNumber: ExtractionField<string>
  transactionTime: ExtractionField<string>
  receiptType: ExtractionField<string>
  countryRegion: ExtractionField<string>
  tip: ExtractionField<Money>
}

export type FinancialDocumentExtraction = InvoiceExtraction | ReceiptExtraction

export interface GlAccount {
  code: string
  name: string
  description: string
}

export interface GlSuggestion {
  accountCode: string
  accountName: string
  confidence: number
  reasoning: string
}

export interface Review {
  id: string
  originalFilename: string
  contentType: string
  sizeBytes: number
  status: ReviewStatus
  documentUrl: string
  classification: { documentType: DocumentType } | null
  extraction: FinancialDocumentExtraction | null
  modelId: string | null
  validationIssues: ValidationIssue[]
  glSuggestion: GlSuggestion | null
  selectedGlAccount: GlAccount | null
  rejectionReason: string | null
  processingError: string | null
  approvalBlockers: string[]
  supplierActionRequired: boolean
  createdAt: string
  updatedAt: string
}

export interface ReviewSummary {
  id: string
  originalFilename: string
  contentType: string
  sizeBytes: number
  status: ReviewStatus
  documentType: FinancialDocumentType | null
  vendorName: string | null
  invoiceNumber: string | null
  invoiceTotal: string | null
  currency: string | null
  issueCount: number
  errorCount: number
  createdAt: string
  updatedAt: string
}

export interface EditableLineItem {
  description: string
  quantity: string
  unit: string
  unitPrice: string
  totalPrice: string
  productCode: string
  itemDate: string
  tax: string
}

export interface ReviewFieldUpdates {
  vendorName?: string | null
  vendorVatId?: string | null
  customerName?: string | null
  customerVatId?: string | null
  invoiceNumber?: string | null
  invoiceDate?: string | null
  dueDate?: string | null
  purchaseOrder?: string | null
  currency?: string | null
  subtotal?: string | null
  totalTax?: string | null
  invoiceTotal?: string | null
  lineItems?: EditableLineItem[] | null
  merchantAddress?: string | null
  merchantPhoneNumber?: string | null
  transactionTime?: string | null
  receiptType?: string | null
  countryRegion?: string | null
  tip?: string | null
}

export interface ReviewUpdateInput {
  fields?: ReviewFieldUpdates
  selectedGlAccountCode?: string | null
}

export interface CorrectionEmailDraft {
  recipientName: string
  subject: string
  body: string
}
