import type {
  Dashboard,
  Invoice,
  InvoiceDetail,
  InvoiceFilters,
  InvoicePage,
} from './types'

export class ApiError extends Error {
  status: number
  detail: unknown

  constructor(status: number, detail: unknown, message: string) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

/** Turn the different FastAPI error shapes into one readable sentence. */
export function errorMessage(data: unknown): string {
  const detail = (data as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((entry: { loc?: unknown[]; msg?: string }) => {
        const where = (entry.loc ?? []).filter((part) => part !== 'body').join(' → ')
        return `${where}: ${entry.msg ?? 'invalid value'}`
      })
      .join('; ')
  }
  if (detail && typeof detail === 'object' && 'message' in detail) {
    return String((detail as { message: unknown }).message)
  }
  return 'Request failed'
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
  if (response.status === 204) return undefined as T

  let data: unknown = null
  try {
    data = await response.json()
  } catch {
    // no JSON body
  }
  if (!response.ok) {
    throw new ApiError(
      response.status,
      (data as { detail?: unknown } | null)?.detail,
      errorMessage(data),
    )
  }
  return data as T
}

function filterParams(filters: InvoiceFilters): URLSearchParams {
  const params = new URLSearchParams()
  if (filters.q.trim()) params.set('q', filters.q.trim())
  if (filters.status) params.set('status', filters.status)
  if (filters.date_from) params.set('date_from', filters.date_from)
  if (filters.date_to) params.set('date_to', filters.date_to)
  return params
}

export function listInvoices(filters: InvoiceFilters, page: number, pageSize: number) {
  const params = filterParams(filters)
  params.set('page', String(page))
  params.set('page_size', String(pageSize))
  return request<InvoicePage>(`/api/invoices?${params}`)
}

/** The export always contains approved invoices only, so status is not sent. */
export function exportUrl(filters: InvoiceFilters): string {
  const params = filterParams({ ...filters, status: '' })
  return `/api/invoices/export.csv?${params}`
}

export const getInvoice = (id: number) => request<InvoiceDetail>(`/api/invoices/${id}`)

export const updateInvoice = (id: number, invoice: Invoice) =>
  request<InvoiceDetail>(`/api/invoices/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(invoice),
  })

export const approveInvoice = (id: number, confirmIssues: boolean) =>
  request<InvoiceDetail>(`/api/invoices/${id}/approve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ confirm_issues: confirmIssues }),
  })

export const deleteInvoice = (id: number) =>
  request<void>(`/api/invoices/${id}`, { method: 'DELETE' })

export function uploadInvoice(file: File) {
  const body = new FormData()
  body.append('file', file)
  return request<InvoiceDetail>('/api/invoices/upload', { method: 'POST', body })
}

export const getDashboard = () => request<Dashboard>('/api/dashboard')

export const getHealth = () => request<{ status: string }>('/api/health')
