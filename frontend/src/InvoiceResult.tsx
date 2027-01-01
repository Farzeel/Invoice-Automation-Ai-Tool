import { formatDate, formatMoney, formatNumber } from './format'
import type { UploadResult } from './types'

function InvoiceResult({ result }: { result: UploadResult }) {
  const { invoice, issues } = result
  const money = (value: string | null) => formatMoney(value, invoice.currency)

  const rows = [
    ['Supplier', invoice.supplier_name ?? '–'],
    ['Invoice number', invoice.invoice_number ?? '–'],
    ['Invoice date', formatDate(invoice.invoice_date)],
    ['Due date', formatDate(invoice.due_date)],
    ['Net amount', money(invoice.net_amount)],
    ['VAT rate (%)', formatNumber(invoice.vat_rate)],
    ['VAT amount', money(invoice.vat_amount)],
    ['Total', money(invoice.gross_amount)],
    ['Currency', invoice.currency ?? '–'],
    ['IBAN', invoice.iban ?? '–'],
    ['VAT ID', invoice.vat_id ?? '–'],
  ]

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold">{result.filename}</h2>
      {issues.length > 0 && (
        <p className="rounded border border-amber-500 p-2">Please check: {issues.join(', ')}</p>
      )}
      <dl className="grid grid-cols-2 gap-1">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="font-medium">{label}</dt>
            <dd className="break-all">{value}</dd>
          </div>
        ))}
      </dl>
      {invoice.line_items.length === 0 ? (
        <p>No line items found.</p>
      ) : (
        <ul className="list-disc pl-5">
          {invoice.line_items.map((item, index) => (
            <li key={index}>
              {formatNumber(item.quantity) } {item.description} × {item.unit_price} = {money(item.total_price)}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default InvoiceResult