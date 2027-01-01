export type LineItem = {
  description: string
  quantity: string | null
  unit_price: string | null
  total_price: string | null
}

export type Invoice = {
  supplier_name: string | null
  invoice_number: string | null
  invoice_date: string | null
  due_date: string | null
  net_amount: string | null
  vat_rate: string | null
  vat_amount: string | null
  gross_amount: string | null
  currency: string | null
  iban: string | null
  vat_id: string | null
  line_items: LineItem[]
}

export type InvoiceStatus = 'needs_review' | 'approved'

export type UploadResult = {
  id: number
  status: InvoiceStatus
  filename: string
  invoice: Invoice
  issues: string[]
}
