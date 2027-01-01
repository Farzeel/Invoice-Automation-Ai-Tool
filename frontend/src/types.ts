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
export type ConfidenceLevel = 'high' | 'medium' | 'low'

export type InvoiceDetail = {
  id: number
  status: InvoiceStatus
  confidence: ConfidenceLevel
  duplicate_of_id: number | null
  approved_at: string | null
  filename: string
  content_type: string
  invoice: Invoice
  issues: string[]
}

export type InvoiceSummary = {
  id: number
  created_at: string
  status: InvoiceStatus
  confidence: ConfidenceLevel
  duplicate_of_id: number | null
  filename: string
  supplier_name: string | null
  invoice_number: string | null
  invoice_date: string | null
  gross_amount: string | null
  currency: string | null
  issues: string[]
}

export type InvoicePage = {
  items: InvoiceSummary[]
  total: number
  page: number
  page_size: number
}

export type InvoiceFilters = {
  q: string
  status: '' | InvoiceStatus
  date_from: string
  date_to: string
}

export type Dashboard = {
  processed: number
  needs_review: number
  approved: number
  duplicates: number
  approved_totals: { currency: string; total: string; invoice_count: number }[]
  evaluation: {
    model: string
    date: string
    file_count: number
    field_accuracy: number
  } | null
  human_corrections: {
    reviewed_invoices: number
    fields_checked: number
    fields_changed: number
    correction_rate: number | null
  }
}
