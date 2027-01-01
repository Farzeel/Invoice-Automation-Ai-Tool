import { useQuery } from '@tanstack/react-query'
import { getDashboard } from './api'
import { formatMoney } from './format'

function Card({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded border p-4">
      <p className="text-3xl font-bold">{value}</p>
      <p className="text-sm">{label}</p>
    </div>
  )
}

function DashboardPage() {
  const dashboard = useQuery({ queryKey: ['dashboard'], queryFn: getDashboard })

  if (dashboard.isPending) return <p>Loading…</p>
  if (dashboard.isError) {
    return <p className="text-red-600">Could not load the dashboard: {dashboard.error.message}</p>
  }

  const { data } = dashboard
  const { evaluation, human_corrections: corrections } = data

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-bold">Dashboard</h2>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Card label="Invoices processed" value={data.processed} />
        <Card label="Needs review" value={data.needs_review} />
        <Card label="Approved" value={data.approved} />
        <Card label="Flagged as duplicate" value={data.duplicates} />
      </div>

      <section className="space-y-2">
        <h3 className="font-bold">Approved total (gross, per currency)</h3>
        {data.approved_totals.length === 0 ? (
          <p>No approved invoices yet.</p>
        ) : (
          <ul className="list-disc pl-5">
            {data.approved_totals.map((row) => (
              <li key={row.currency}>
                {formatMoney(row.total, row.currency === 'unknown' ? null : row.currency)}
                {row.currency === 'unknown' && ' (no currency)'} · {row.invoice_count} invoices
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        <div className="space-y-1 rounded border p-4">
          <h3 className="font-bold">AI accuracy on the test set</h3>
          {evaluation ? (
            <>
              <p className="text-2xl font-bold">{evaluation.field_accuracy.toFixed(1)} %</p>
              <p className="text-sm">
                Field accuracy on {evaluation.file_count} synthetic invoices, model{' '}
                {evaluation.model}, run on {evaluation.date.slice(0, 10)}.
              </p>
            </>
          ) : (
            <p className="text-sm">
              No evaluation yet. Run <code>python evaluate.py</code> in the backend folder.
            </p>
          )}
          <p className="text-xs">
            This measures the AI on known test files. It says little about your real invoices.
          </p>
        </div>

        <div className="space-y-1 rounded border p-4">
          <h3 className="font-bold">Human correction rate</h3>
          {corrections.correction_rate === null ? (
            <p className="text-sm">No approved invoices yet.</p>
          ) : (
            <>
              <p className="text-2xl font-bold">{corrections.correction_rate.toFixed(1)} %</p>
              <p className="text-sm">
                Reviewers changed {corrections.fields_changed} of {corrections.fields_checked}{' '}
                fields on {corrections.reviewed_invoices} approved invoices.
              </p>
            </>
          )}
          <p className="text-xs">
            This measures your real invoices. A lower rate means the AI needs less fixing.
          </p>
        </div>
      </section>
    </div>
  )
}

export default DashboardPage
