import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError, approveInvoice, deleteInvoice, getInvoice, updateInvoice } from './api'
import { buildPayload, emptyItem, FIELDS, toForm, toItems } from './formPayload'
import type { FieldKey, Form, FormErrors, ItemForm } from './formPayload'
import type { Invoice, InvoiceDetail } from './types'

function ReviewPage() {
  const { id: idParam } = useParams()
  const id = Number(idParam)
  const invoice = useQuery({
    queryKey: ['invoice', id],
    queryFn: () => getInvoice(id),
    enabled: Number.isInteger(id),
  })

  if (!Number.isInteger(id)) return <p>Invalid invoice number.</p>
  if (invoice.isPending) return <p>Loading…</p>
  if (invoice.isError) {
    return (
      <div className="space-y-3">
        <Link to="/" className="rounded border px-3 py-1">← Back</Link>
        <p className="text-red-600">Could not load this invoice: {invoice.error.message}</p>
      </div>
    )
  }

  // The key gives every invoice its own form state
  return <ReviewForm key={id} detail={invoice.data} />
}

function ReviewForm({ detail }: { detail: InvoiceDetail }) {
  const id = detail.id
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  // What the form looked like when it was last loaded or saved (to detect edits)
  const [initial, setInitial] = useState(() => ({
    form: toForm(detail.invoice),
    items: toItems(detail.invoice),
  }))
  const [form, setForm] = useState<Form>(initial.form)
  const [items, setItems] = useState<ItemForm[]>(initial.items)
  const [fieldErrors, setFieldErrors] = useState<FormErrors>({})
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const dirty =
    JSON.stringify({ form, items }) !== JSON.stringify(initial)

  function refreshLists() {
    queryClient.invalidateQueries({ queryKey: ['invoices'] })
    queryClient.invalidateQueries({ queryKey: ['dashboard'] })
  }

  const save = useMutation({
    mutationFn: (invoice: Invoice) => updateInvoice(id, invoice),
    onSuccess: (saved) => {
      queryClient.setQueryData(['invoice', id], saved)
      refreshLists()
    },
  })

  const approve = useMutation({
    mutationFn: (confirmIssues: boolean) => approveInvoice(id, confirmIssues),
    onSuccess: (saved) => {
      queryClient.setQueryData(['invoice', id], saved)
      refreshLists()
    },
  })

  const remove = useMutation({
    mutationFn: () => deleteInvoice(id),
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: ['invoice', id] })
      refreshLists()
      navigate('/')
    },
  })

  const busy = save.isPending || approve.isPending || remove.isPending

  async function handleSave() {
    setError('')
    setMessage('')
    const { payload, errors } = buildPayload(form, items)
    setFieldErrors(errors)
    if (!payload) {
      setError('Please fix the marked fields first.')
      return
    }
    try {
      const saved = await save.mutateAsync(payload)
      const next = { form: toForm(saved.invoice), items: toItems(saved.invoice) }
      setInitial(next)
      setForm(next.form)
      setItems(next.items)
      setFieldErrors({})
      setMessage(
        detail.status === 'approved'
          ? 'Saved. The invoice needs to be approved again.'
          : `Saved. Checks were run again (${saved.issues.length} open issues).`,
      )
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Save failed')
    }
  }

  async function handleApprove() {
    setError('')
    setMessage('')
    try {
      await approve.mutateAsync(false)
      setMessage('Approved.')
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) {
        const issues = (caught.detail as { issues?: string[] }).issues ?? []
        const ok = window.confirm(
          `This invoice still has open issues:\n\n${issues.join('\n')}\n\nApprove anyway?`,
        )
        if (!ok) return
        try {
          await approve.mutateAsync(true)
          setMessage('Approved.')
        } catch (second) {
          setError(second instanceof Error ? second.message : 'Approval failed')
        }
        return
      }
      setError(caught instanceof Error ? caught.message : 'Approval failed')
    }
  }

  function handleDelete() {
    if (!window.confirm('Delete this invoice and its file?')) return
    setError('')
    remove.mutate(undefined, {
      onError: (caught) => setError(caught.message),
    })
  }

  function changeItem(index: number, key: keyof ItemForm, value: string) {
    setItems((current) =>
      current.map((item, position) => (position === index ? { ...item, [key]: value } : item)),
    )
  }

  const flagged = (key: FieldKey) =>
    detail.issues.some((issue) => issue === `missing_${key}` || issue === `invalid_${key}`)
  const fileUrl = `/api/invoices/${id}/file`
  const approved = detail.status === 'approved'

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link to="/" className="rounded border px-3 py-1">← Back</Link>
        <h2 className="truncate text-xl font-bold">
          #{detail.id} · {detail.filename}
        </h2>
        <span
          className={`rounded border px-2 py-0.5 text-sm ${
            approved ? 'border-green-600 text-green-700' : ''
          }`}
        >
          {approved ? 'Approved' : 'Needs review'} · confidence: {detail.confidence}
        </span>
      </div>

      {detail.duplicate_of_id !== null && (
        <p className="rounded border border-red-500 p-2">
          Duplicate warning: matches saved invoice{' '}
          <Link to={`/invoices/${detail.duplicate_of_id}`} className="underline">
            #{detail.duplicate_of_id}
          </Link>
        </p>
      )}
      {detail.issues.length > 0 && (
        <p className="rounded border border-amber-500 p-2">
          Please check: {detail.issues.join(', ')}
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="h-[80vh] overflow-auto rounded border">
          {detail.content_type === 'application/pdf' ? (
            <iframe src={fileUrl} title="Invoice document" className="h-full w-full" />
          ) : (
            <img src={fileUrl} alt="Invoice document" className="w-full" />
          )}
        </div>

        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-2">
            {FIELDS.map(({ key, label }) => (
              <label key={key} className="block text-sm">
                <span className="font-medium">{label}</span>
                <input
                  value={form[key]}
                  onChange={(event) => setForm({ ...form, [key]: event.target.value })}
                  className={`mt-1 block w-full rounded border p-1 ${
                    fieldErrors[key] ? 'border-red-600' : flagged(key) ? 'border-amber-500' : ''
                  }`}
                />
                {fieldErrors[key] && <span className="text-xs text-red-600">{fieldErrors[key]}</span>}
              </label>
            ))}
          </div>

          <div className="space-y-2">
            <h3 className="font-bold">Line items</h3>
            {items.length === 0 && <p className="text-sm">No line items.</p>}
            {items.map((item, index) => (
              <div key={index}>
                <div className="grid grid-cols-[3fr_1fr_1fr_1fr_auto] gap-1">
                  {(
                    [
                      ['description', 'Description'],
                      ['quantity', 'Qty'],
                      ['unit_price', 'Unit'],
                      ['total_price', 'Total'],
                    ] as const
                  ).map(([key, placeholder]) => (
                    <input
                      key={key}
                      placeholder={placeholder}
                      value={item[key]}
                      onChange={(event) => changeItem(index, key, event.target.value)}
                      className={`rounded border p-1 ${
                        fieldErrors[`item-${index}-${key}`] ? 'border-red-600' : ''
                      }`}
                    />
                  ))}
                  <button
                    onClick={() => setItems(items.filter((_, position) => position !== index))}
                    className="rounded border px-2"
                    aria-label="Remove line item"
                  >
                    ✕
                  </button>
                </div>
                {Object.entries(fieldErrors)
                  .filter(([key]) => key.startsWith(`item-${index}-`))
                  .map(([key, text]) => (
                    <p key={key} className="text-xs text-red-600">{text}</p>
                  ))}
              </div>
            ))}
            <button
              onClick={() => setItems([...items, { ...emptyItem }])}
              className="rounded border px-3 py-1 text-sm"
            >
              + Add line item
            </button>
          </div>

          {error && <p className="text-red-600">{error}</p>}
          {message && <p className="text-green-700">{message}</p>}
          {dirty && !approved && <p className="text-sm">You have unsaved changes. Save before approving.</p>}

          <div className="flex flex-wrap gap-2">
            <button
              onClick={handleSave}
              disabled={busy || !dirty}
              className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
            >
              {save.isPending ? 'Saving…' : 'Save corrections'}
            </button>
            {!approved && (
              <button
                onClick={handleApprove}
                disabled={busy || dirty}
                className="rounded bg-green-700 px-4 py-2 text-white disabled:opacity-50"
              >
                {approve.isPending ? 'Approving…' : 'Approve'}
              </button>
            )}
            <button
              onClick={handleDelete}
              disabled={busy}
              className="rounded border border-red-600 px-4 py-2 text-red-600 disabled:opacity-50"
            >
              Delete
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default ReviewPage
