import type {
  EditableLineItem,
  ExtractionField,
  FinancialDocumentExtraction,
  Money,
  Review,
  ReviewFieldUpdates,
  ReviewUpdateInput,
} from './types'

export interface ReviewFormState {
  vendorName: string
  vendorVatId: string
  customerName: string
  customerVatId: string
  invoiceNumber: string
  invoiceDate: string
  dueDate: string
  purchaseOrder: string
  currency: string
  subtotal: string
  totalTax: string
  invoiceTotal: string
  merchantAddress: string
  merchantPhoneNumber: string
  transactionTime: string
  receiptType: string
  countryRegion: string
  tip: string
  lineItems: EditableLineItem[]
  selectedGlAccountCode: string
}

export type ScalarReviewFormKey = Exclude<keyof ReviewFormState, 'lineItems' | 'selectedGlAccountCode'>

export function createReviewForm(review: Review): ReviewFormState {
  const extraction = requireExtraction(review)
  const receipt = extraction.documentType === 'receipt' ? extraction : null
  return {
    vendorName: fieldValue(extraction.vendorName),
    vendorVatId: fieldValue(extraction.vendorVatId),
    customerName: fieldValue(extraction.customerName),
    customerVatId: fieldValue(extraction.customerVatId),
    invoiceNumber: fieldValue(extraction.invoiceNumber),
    invoiceDate: fieldValue(extraction.invoiceDate),
    dueDate: fieldValue(extraction.dueDate),
    purchaseOrder: fieldValue(extraction.purchaseOrder),
    currency: fieldValue(extraction.currency),
    subtotal: moneyValue(extraction.subtotal),
    totalTax: moneyValue(extraction.totalTax),
    invoiceTotal: moneyValue(extraction.invoiceTotal),
    merchantAddress: receipt === null ? '' : fieldValue(receipt.merchantAddress),
    merchantPhoneNumber: receipt === null ? '' : fieldValue(receipt.merchantPhoneNumber),
    transactionTime: receipt === null ? '' : fieldValue(receipt.transactionTime),
    receiptType: receipt === null ? '' : fieldValue(receipt.receiptType),
    countryRegion: receipt === null ? '' : fieldValue(receipt.countryRegion),
    tip: receipt === null ? '' : moneyValue(receipt.tip),
    lineItems: extraction.lineItems.map((item) => ({
      description: fieldValue(item.description),
      quantity: fieldValue(item.quantity),
      unit: fieldValue(item.unit),
      unitPrice: moneyValue(item.unitPrice),
      totalPrice: moneyValue(item.totalPrice),
      productCode: fieldValue(item.productCode),
      itemDate: fieldValue(item.itemDate),
      tax: moneyValue(item.tax),
    })),
    selectedGlAccountCode: review.selectedGlAccount?.code ?? '',
  }
}

export function emptyLineItem(): EditableLineItem {
  return {
    description: '',
    quantity: '',
    unit: '',
    unitPrice: '',
    totalPrice: '',
    productCode: '',
    itemDate: '',
    tax: '',
  }
}

export function buildReviewUpdate(review: Review, form: ReviewFormState): ReviewUpdateInput {
  const initial = createReviewForm(review)
  const fields: ReviewFieldUpdates = {}

  includeChanged(fields, 'vendorName', form.vendorName, initial.vendorName)
  includeChanged(fields, 'vendorVatId', form.vendorVatId, initial.vendorVatId)
  includeChanged(fields, 'customerName', form.customerName, initial.customerName)
  includeChanged(fields, 'customerVatId', form.customerVatId, initial.customerVatId)
  includeChanged(fields, 'invoiceNumber', form.invoiceNumber, initial.invoiceNumber)
  includeChanged(fields, 'invoiceDate', form.invoiceDate, initial.invoiceDate)
  includeChanged(fields, 'dueDate', form.dueDate, initial.dueDate)
  includeChanged(fields, 'purchaseOrder', form.purchaseOrder, initial.purchaseOrder)
  includeChanged(fields, 'currency', form.currency.toUpperCase(), initial.currency)
  includeChanged(fields, 'subtotal', form.subtotal, initial.subtotal)
  includeChanged(fields, 'totalTax', form.totalTax, initial.totalTax)
  includeChanged(fields, 'invoiceTotal', form.invoiceTotal, initial.invoiceTotal)

  if (review.extraction?.documentType === 'receipt') {
    includeChanged(fields, 'merchantAddress', form.merchantAddress, initial.merchantAddress)
    includeChanged(
      fields,
      'merchantPhoneNumber',
      form.merchantPhoneNumber,
      initial.merchantPhoneNumber,
    )
    includeChanged(fields, 'transactionTime', form.transactionTime, initial.transactionTime)
    includeChanged(fields, 'receiptType', form.receiptType, initial.receiptType)
    includeChanged(fields, 'countryRegion', form.countryRegion, initial.countryRegion)
    includeChanged(fields, 'tip', form.tip, initial.tip)
  }

  const normalizedLines = normalizeLineItems(form.lineItems)
  if (JSON.stringify(normalizedLines) !== JSON.stringify(normalizeLineItems(initial.lineItems))) {
    fields.lineItems = normalizedLines
  }

  const update: ReviewUpdateInput = {}
  if (Object.keys(fields).length > 0) update.fields = fields
  if (form.selectedGlAccountCode !== initial.selectedGlAccountCode) {
    update.selectedGlAccountCode = blankToNull(form.selectedGlAccountCode)
  }
  return update
}

export function hasReviewChanges(review: Review, form: ReviewFormState): boolean {
  const update = buildReviewUpdate(review, form)
  return update.fields !== undefined || 'selectedGlAccountCode' in update
}

export function missingRequiredFields(
  extraction: FinancialDocumentExtraction,
  form: ReviewFormState,
): string[] {
  const missing: string[] = []
  if (extraction.documentType === 'invoice') {
    requireText(missing, form.vendorName, 'Supplier name')
    requireText(missing, form.vendorVatId, 'Supplier VAT number')
    requireText(missing, form.customerName, 'Customer name')
    requireText(missing, form.customerVatId, 'Customer VAT number')
    requireText(missing, form.invoiceNumber, 'Invoice number')
    requireText(missing, form.invoiceDate, 'Invoice date')
    requireText(missing, form.currency, 'Currency')
    requirePositive(missing, form.invoiceTotal, 'Invoice total')
  } else {
    requireText(missing, form.vendorName, 'Merchant name')
    requireText(missing, form.invoiceDate, 'Transaction date')
    requireText(missing, form.currency, 'Currency')
    requirePositive(missing, form.invoiceTotal, 'Receipt total')
    requireText(missing, form.totalTax, 'VAT total')
  }
  return missing
}

type ScalarUpdateKey = Exclude<keyof ReviewFieldUpdates, 'lineItems'>

function includeChanged<Key extends ScalarUpdateKey>(
  fields: ReviewFieldUpdates,
  key: Key,
  value: string,
  initial: string,
) {
  const normalized = blankToNull(value)
  if (normalized !== blankToNull(initial)) fields[key] = normalized
}

function normalizeLineItems(items: EditableLineItem[]): EditableLineItem[] {
  return items.map((item) => ({
    description: item.description.trim(),
    quantity: item.quantity.trim(),
    unit: item.unit.trim(),
    unitPrice: item.unitPrice.trim(),
    totalPrice: item.totalPrice.trim(),
    productCode: item.productCode.trim(),
    itemDate: item.itemDate.trim(),
    tax: item.tax.trim(),
  }))
}

function blankToNull(value: string): string | null {
  const normalized = value.trim()
  return normalized === '' ? null : normalized
}

function fieldValue(field: ExtractionField<string>): string {
  return field.value ?? ''
}

function moneyValue(field: ExtractionField<Money>): string {
  return field.value?.amount ?? ''
}

function requireExtraction(review: Review): FinancialDocumentExtraction {
  if (review.extraction === null) throw new Error('A ready review must include extracted fields.')
  return review.extraction
}

function requireText(missing: string[], value: string, label: string) {
  if (value.trim() === '') missing.push(label)
}

function requirePositive(missing: string[], value: string, label: string) {
  const amount = Number(value)
  if (value.trim() === '' || !Number.isFinite(amount) || amount <= 0) missing.push(label)
}
