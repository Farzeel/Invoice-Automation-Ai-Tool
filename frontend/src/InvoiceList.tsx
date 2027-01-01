import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { exportUrl, listInvoices } from './api'
import { formatDate, formatMoney } from './format'
import type { InvoiceFilters } from './types'

const PAGE_SIZE = 10

function useDebounced<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delayMs)
    return () => clearTimeout(timer)
  }, [value, delayMs])
  return debounced
}

function InvoiceList() {
  const [filters, setFilters] = useState<InvoiceFilters>({
    q: '',
    status: '',
    date_from: '',
    date_to: '',
  })
  const [page, setPage] = useState(1)
  // wait until the user stops typing before asking the server
  const applied = useDebounced(filters, 300)

  const list = useQuery({
    queryKey: ['invoices', applied, page],
    queryFn: () => listInvoices(applied, page, PAGE_SIZE),
    placeholderData: keepPreviousData,
  })

  function change(update: Partial<InvoiceFilters>) {
    setFilters({ ...filters, ...update })
    setPage(1)
  }

  const totalPages = list.data ? Math.max(1, Math.ceil(list.data.total / PAGE_SIZE)) : 1
  const filtersActive = Object.values(filters).some((value) => value !== '')

  return (
    <section className="mt-8 space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h2 className="text-xl font-bold">Invoices</h2>
        <a href={exportUrl(applied)} className="rounded border px-3 py-1 text-sm">
          Export approved as CSV
        </a>
      </div>

      <div className="grid gap-2 sm:grid-cols-4">
        <input
          placeholder="Search supplier or number"
          value={filters.q}
          onChange={(event) => change({ q: event.target.value })}
          className="rounded border p-1"
        />
        <select
          value={filters.status}
          onChange={(event) => change({ status: event.target.value as InvoiceFilters['status'] })}
          className="rounded border p-1"
          aria-label="Status"
        >
          <option value="">All statuses</option>
          <option value="needs_review">Needs review</option>
          <option value="approved">Approved</option>
        </select>
        <input
          type="date"
          value={filters.date_from}
          onChange={(event) => change({ date_from: event.target.value })}
          className="rounded border p-1"
          aria-label="Invoice date from"
        />
        <input
          type="date"
          value={filters.date_to}
          onChange={(event) => change({ date_to: event.target.value })}
          className="rounded border p-1"
          aria-label="Invoice date to"
        />
      </div>
      <p className="text-xs">Date filters use the invoice date. The export ignores the status filter.</p>

      {list.isPending && <p>Loading…</p>}
      {list.isError && <p className="text-red-600">Could not load invoices: {list.error.message}</p>}
      {list.data?.total === 0 && (
        <p>{filtersActive ? 'No invoices match these filters.' : 'No invoices yet. Upload one above.'}</p>
      )}

      {list.data && list.data.total > 0 && (
        <>
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b">
                <th className="p-1">#</th>
                <th className="p-1">Supplier</th>
                <th className="p-1">Number</th>
                <th className="p-1">Date</th>
                <th className="p-1">Total</th>
                <th className="p-1">Status</th>
                <th className="p-1">Confidence</th>
                <th className="p-1">Issues</th>
                <th className="p-1"></th>
              </tr>
            </thead>
            <tbody>
              {list.data.items.map((item) => (
                <tr key={item.id} className="border-b">
                  <td className="p-1">{item.id}</td>
                  <td className="p-1">{item.supplier_name ?? '–'}</td>
                  <td className="p-1">{item.invoice_number ?? '–'}</td>
                  <td className="p-1">{formatDate(item.invoice_date)}</td>
                  <td className="p-1">{formatMoney(item.gross_amount, item.currency)}</td>
                  <td className="p-1">{item.status === 'approved' ? 'Approved' : 'Needs review'}</td>
                  <td className="p-1">{item.confidence}</td>
                  <td className="p-1">
                    {item.issues.length}
                    {item.duplicate_of_id !== null && ' (duplicate)'}
                  </td>
                  <td className="p-1">
                    <Link to={`/invoices/${item.id}`} className="rounded border px-2 py-0.5">
                      {item.status === 'approved' ? 'Open' : 'Review'}
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="flex items-center gap-3 text-sm">
            <button
              onClick={() => setPage(page - 1)}
              disabled={page <= 1}
              className="rounded border px-3 py-1 disabled:opacity-50"
            >
              Previous
            </button>
            <span>
              Page {page} of {totalPages} · {list.data.total} invoices
            </span>
            <button
              onClick={() => setPage(page + 1)}
              disabled={page >= totalPages}
              className="rounded border px-3 py-1 disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </>
      )}
    </section>
  )
}

export default InvoiceList
