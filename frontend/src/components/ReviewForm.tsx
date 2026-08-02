import { emptyLineItem } from '../lib/reviewForm'
import type { ReviewFormState, ScalarReviewFormKey } from '../lib/reviewForm'
import type {
  EditableLineItem,
  ExtractionField,
  FinancialDocumentExtraction,
  Money,
  ValidationIssue,
} from '../lib/types'

interface ReviewFormProps {
  extraction: FinancialDocumentExtraction
  form: ReviewFormState
  issues: ValidationIssue[]
  readOnly: boolean
  onChange: (form: ReviewFormState) => void
}

export function ReviewForm({ extraction, form, issues, readOnly, onChange }: ReviewFormProps) {
  const invoice = extraction.documentType === 'invoice'

  function changeField(key: ScalarReviewFormKey, value: string) {
    onChange({ ...form, [key]: value })
  }

  function changeLine(index: number, key: keyof EditableLineItem, value: string) {
    onChange({
      ...form,
      lineItems: form.lineItems.map((item, itemIndex) =>
        itemIndex === index ? { ...item, [key]: value } : item,
      ),
    })
  }

  function removeLine(index: number) {
    onChange({ ...form, lineItems: form.lineItems.filter((_, itemIndex) => itemIndex !== index) })
  }

  return (
    <div className="space-y-6">
      <FormSection
        eyebrow={invoice ? 'Invoice parties' : 'Merchant'}
        title={invoice ? 'Supplier and customer' : 'Merchant details'}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <ReviewField
            id="field-vendor_name"
            label={invoice ? 'Supplier name' : 'Merchant name'}
            value={form.vendorName}
            required
            readOnly={readOnly}
            evidence={extraction.vendorName}
            issues={forField(issues, 'vendor_name')}
            onChange={(value) => changeField('vendorName', value)}
          />
          <ReviewField
            id="field-vendor_vat_id"
            label={invoice ? 'Supplier VAT number' : 'Merchant VAT number'}
            value={form.vendorVatId}
            required={invoice}
            readOnly={readOnly}
            evidence={extraction.vendorVatId}
            issues={forField(issues, 'vendor_vat_id')}
            onChange={(value) => changeField('vendorVatId', value)}
          />
          {invoice ? (
            <>
              <ReviewField
                id="field-customer_name"
                label="Customer name"
                value={form.customerName}
                required
                readOnly={readOnly}
                evidence={extraction.customerName}
                issues={forField(issues, 'customer_name')}
                onChange={(value) => changeField('customerName', value)}
              />
              <ReviewField
                id="field-customer_vat_id"
                label="Customer VAT number"
                value={form.customerVatId}
                required
                readOnly={readOnly}
                evidence={extraction.customerVatId}
                issues={forField(issues, 'customer_vat_id')}
                onChange={(value) => changeField('customerVatId', value)}
              />
            </>
          ) : (
            <>
              <ReviewField
                id="field-merchant_address"
                label="Merchant address"
                value={form.merchantAddress}
                readOnly={readOnly}
                evidence={extraction.merchantAddress}
                issues={forField(issues, 'merchant_address')}
                onChange={(value) => changeField('merchantAddress', value)}
              />
              <ReviewField
                id="field-merchant_phone_number"
                label="Merchant phone"
                value={form.merchantPhoneNumber}
                type="tel"
                readOnly={readOnly}
                evidence={extraction.merchantPhoneNumber}
                issues={forField(issues, 'merchant_phone_number')}
                onChange={(value) => changeField('merchantPhoneNumber', value)}
              />
            </>
          )}
        </div>
      </FormSection>

      <FormSection
        eyebrow={invoice ? 'Invoice identity' : 'Transaction'}
        title={invoice ? 'Reference and dates' : 'Receipt details'}
      >
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {invoice && (
            <ReviewField
              id="field-invoice_number"
              label="Invoice number"
              value={form.invoiceNumber}
              required
              readOnly={readOnly}
              evidence={extraction.invoiceNumber}
              issues={forField(issues, 'invoice_number')}
              onChange={(value) => changeField('invoiceNumber', value)}
            />
          )}
          <ReviewField
            id="field-invoice_date"
            label={invoice ? 'Invoice date' : 'Transaction date'}
            value={form.invoiceDate}
            type="date"
            required
            readOnly={readOnly}
            evidence={extraction.invoiceDate}
            issues={forField(issues, 'invoice_date')}
            onChange={(value) => changeField('invoiceDate', value)}
          />
          {invoice ? (
            <>
              <ReviewField
                id="field-due_date"
                label="Due date"
                value={form.dueDate}
                type="date"
                readOnly={readOnly}
                evidence={extraction.dueDate}
                issues={forField(issues, 'due_date')}
                onChange={(value) => changeField('dueDate', value)}
              />
              <ReviewField
                id="field-purchase_order"
                label="Purchase order"
                value={form.purchaseOrder}
                readOnly={readOnly}
                evidence={extraction.purchaseOrder}
                issues={forField(issues, 'purchase_order')}
                onChange={(value) => changeField('purchaseOrder', value)}
              />
            </>
          ) : (
            <>
              <ReviewField
                id="field-transaction_time"
                label="Transaction time"
                value={form.transactionTime}
                type="time"
                readOnly={readOnly}
                evidence={extraction.transactionTime}
                issues={forField(issues, 'transaction_time')}
                onChange={(value) => changeField('transactionTime', value)}
              />
              <ReviewField
                id="field-receipt_type"
                label="Receipt type"
                value={form.receiptType}
                readOnly={readOnly}
                evidence={extraction.receiptType}
                issues={forField(issues, 'receipt_type')}
                onChange={(value) => changeField('receiptType', value)}
              />
              <ReviewField
                id="field-country_region"
                label="Country / region"
                value={form.countryRegion}
                readOnly={readOnly}
                evidence={extraction.countryRegion}
                issues={forField(issues, 'country_region')}
                onChange={(value) => changeField('countryRegion', value)}
              />
            </>
          )}
        </div>
      </FormSection>

      <FormSection eyebrow="Financial values" title="Currency and totals">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
          <ReviewField
            id="field-currency"
            label="Currency"
            value={form.currency}
            required
            maxLength={3}
            readOnly={readOnly}
            evidence={extraction.currency}
            issues={forField(issues, 'currency')}
            onChange={(value) => changeField('currency', value.toUpperCase())}
          />
          <ReviewField
            id="field-subtotal"
            label="Subtotal"
            value={form.subtotal}
            inputMode="decimal"
            readOnly={readOnly}
            evidence={extraction.subtotal}
            issues={forField(issues, 'subtotal')}
            onChange={(value) => changeField('subtotal', value)}
          />
          <ReviewField
            id="field-total_tax"
            label="VAT total"
            value={form.totalTax}
            inputMode="decimal"
            required={!invoice}
            readOnly={readOnly}
            evidence={extraction.totalTax}
            issues={forField(issues, 'total_tax')}
            onChange={(value) => changeField('totalTax', value)}
          />
          <ReviewField
            id="field-invoice_total"
            label={invoice ? 'Invoice total' : 'Receipt total'}
            value={form.invoiceTotal}
            inputMode="decimal"
            required
            readOnly={readOnly}
            evidence={extraction.invoiceTotal}
            issues={forField(issues, 'invoice_total')}
            onChange={(value) => changeField('invoiceTotal', value)}
          />
          {!invoice && (
            <ReviewField
              id="field-tip"
              label="Tip"
              value={form.tip}
              inputMode="decimal"
              readOnly={readOnly}
              evidence={extraction.tip}
              issues={forField(issues, 'tip')}
              onChange={(value) => changeField('tip', value)}
            />
          )}
        </div>
      </FormSection>

      <FormSection eyebrow="Document detail" title="Line items" id="field-line_items">
        {form.lineItems.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-stone-300 bg-stone-50 p-5 text-sm text-stone-500">
            No line items were extracted. {readOnly ? '' : 'Add a row if the document contains one.'}
          </p>
        ) : (
          <div className="space-y-4">
            {form.lineItems.map((item, index) => (
              <LineItemEditor
                key={index}
                index={index}
                item={item}
                evidence={extraction.lineItems[index]}
                readOnly={readOnly}
                onChange={(key, value) => changeLine(index, key, value)}
                onRemove={() => removeLine(index)}
              />
            ))}
          </div>
        )}
        {forField(issues, 'line_items').map((issue) => (
          <FieldIssue key={issue.code} issue={issue} />
        ))}
        {!readOnly && (
          <button
            type="button"
            onClick={() => onChange({ ...form, lineItems: [...form.lineItems, emptyLineItem()] })}
            className="secondary-action mt-4"
          >
            Add line item
          </button>
        )}
      </FormSection>
    </div>
  )
}

function FormSection({
  children,
  eyebrow,
  id,
  title,
}: {
  children: React.ReactNode
  eyebrow: string
  id?: string
  title: string
}) {
  return (
    <section id={id} className="scroll-mt-24 rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6">
      <p className="text-xs font-bold uppercase tracking-[0.14em] text-stone-500">{eyebrow}</p>
      <h2 className="mt-1 text-xl font-semibold text-stone-950">{title}</h2>
      <div className="mt-5">{children}</div>
    </section>
  )
}

function ReviewField({
  evidence,
  id,
  inputMode,
  issues,
  label,
  maxLength,
  onChange,
  readOnly,
  required = false,
  type = 'text',
  value,
}: {
  evidence: ExtractionField<string> | ExtractionField<Money>
  id: string
  inputMode?: 'decimal'
  issues: ValidationIssue[]
  label: string
  maxLength?: number
  onChange: (value: string) => void
  readOnly: boolean
  required?: boolean
  type?: 'text' | 'date' | 'time' | 'tel'
  value: string
}) {
  const issueIds = issues.map((_, index) => `${id}-issue-${index}`).join(' ') || undefined
  const extractedValue =
    evidence.value !== null && typeof evidence.value === 'object'
      ? evidence.value.amount
      : (evidence.value ?? '')
  const edited = value.trim() !== extractedValue.trim()

  return (
    <div id={id} className="scroll-mt-24">
      <div className="mb-2 flex min-h-6 flex-wrap items-center justify-between gap-2">
        <label htmlFor={`${id}-input`} className="text-sm font-semibold text-stone-800">
          {label} {required && <span className="text-coral-600">*</span>}
        </label>
        <EvidenceBadge evidence={evidence} edited={edited && !readOnly} />
      </div>
      <input
        id={`${id}-input`}
        value={value}
        type={type}
        inputMode={inputMode}
        maxLength={maxLength}
        readOnly={readOnly}
        required={required}
        aria-invalid={issues.some((issue) => issue.severity === 'error') || undefined}
        aria-describedby={issueIds}
        onChange={(event) => onChange(event.currentTarget.value)}
        className={`review-input ${readOnly ? 'bg-stone-50 text-stone-600' : 'bg-white'} ${
          issues.some((issue) => issue.severity === 'error') ? 'border-red-300' : 'border-stone-300'
        }`}
      />
      {evidence.content !== null && evidence.content.trim() !== '' && (
        <p className="mt-1.5 truncate text-xs text-stone-400" title={evidence.content}>
          Source text: {evidence.content}
        </p>
      )}
      {issues.map((issue, index) => (
        <FieldIssue key={`${issue.code}-${index}`} id={`${id}-issue-${index}`} issue={issue} />
      ))}
    </div>
  )
}

function EvidenceBadge({
  edited,
  evidence,
}: {
  edited: boolean
  evidence: ExtractionField<string> | ExtractionField<Money>
}) {
  if (edited) {
    return <span className="rounded-full bg-coral-50 px-2 py-1 text-[0.65rem] font-bold text-coral-600">Unsaved edit</span>
  }
  const source =
    evidence.source === 'document_intelligence'
      ? 'Document Intelligence'
      : evidence.source === 'reviewer'
        ? 'Reviewer'
        : evidence.source.replaceAll('_', ' ')
  const confidence =
    evidence.confidence === null ? '' : ` · ${Math.round(evidence.confidence * 100)}%`
  return (
    <span className="rounded-full bg-forest-50 px-2 py-1 text-[0.65rem] font-bold capitalize text-forest-700">
      {source}
      {confidence}
    </span>
  )
}

function FieldIssue({ id, issue }: { id?: string; issue: ValidationIssue }) {
  return (
    <p
      id={id}
      className={`mt-2 text-xs leading-5 ${
        issue.severity === 'error' ? 'text-red-700' : 'text-amber-700'
      }`}
    >
      {issue.message}
    </p>
  )
}

function LineItemEditor({
  evidence,
  index,
  item,
  onChange,
  onRemove,
  readOnly,
}: {
  evidence: FinancialDocumentExtraction['lineItems'][number] | undefined
  index: number
  item: EditableLineItem
  onChange: (key: keyof EditableLineItem, value: string) => void
  onRemove: () => void
  readOnly: boolean
}) {
  return (
    <fieldset className="rounded-2xl border border-stone-200 bg-stone-50/70 p-4">
      <legend className="px-2 text-sm font-semibold text-stone-700">Line item {index + 1}</legend>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-stone-500">
          {evidence === undefined
            ? 'Reviewer-added row'
            : `Source: ${evidence.description.source.replaceAll('_', ' ')}${
                evidence.description.confidence === null
                  ? ''
                  : ` · ${Math.round(evidence.description.confidence * 100)}% confidence`
              }`}
        </p>
        {!readOnly && (
          <button
            type="button"
            onClick={onRemove}
            className="text-xs font-semibold text-red-700 underline underline-offset-4"
          >
            Remove row
          </button>
        )}
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <LineInput label="Description" value={item.description} readOnly={readOnly} onChange={(value) => onChange('description', value)} />
        <LineInput label="Quantity" value={item.quantity} inputMode="decimal" readOnly={readOnly} onChange={(value) => onChange('quantity', value)} />
        <LineInput label="Unit" value={item.unit} readOnly={readOnly} onChange={(value) => onChange('unit', value)} />
        <LineInput label="Unit price" value={item.unitPrice} inputMode="decimal" readOnly={readOnly} onChange={(value) => onChange('unitPrice', value)} />
        <LineInput label="Total price" value={item.totalPrice} inputMode="decimal" readOnly={readOnly} onChange={(value) => onChange('totalPrice', value)} />
        <LineInput label="Product code" value={item.productCode} readOnly={readOnly} onChange={(value) => onChange('productCode', value)} />
        <LineInput label="Item date" value={item.itemDate} type="date" readOnly={readOnly} onChange={(value) => onChange('itemDate', value)} />
        <LineInput label="Tax" value={item.tax} inputMode="decimal" readOnly={readOnly} onChange={(value) => onChange('tax', value)} />
      </div>
    </fieldset>
  )
}

function LineInput({
  inputMode,
  label,
  onChange,
  readOnly,
  type = 'text',
  value,
}: {
  inputMode?: 'decimal'
  label: string
  onChange: (value: string) => void
  readOnly: boolean
  type?: 'text' | 'date'
  value: string
}) {
  return (
    <label className="text-xs font-semibold text-stone-600">
      {label}
      <input
        value={value}
        type={type}
        inputMode={inputMode}
        readOnly={readOnly}
        onChange={(event) => onChange(event.currentTarget.value)}
        className="review-input mt-1.5 border-stone-300 bg-white text-sm"
      />
    </label>
  )
}

function forField(issues: ValidationIssue[], field: string): ValidationIssue[] {
  return issues.filter((issue) => issue.field === field)
}
