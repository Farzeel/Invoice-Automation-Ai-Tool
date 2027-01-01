import { useState } from 'react'
import type { UploadResult } from './types'
import InvoiceResult from './InvoiceResult'

function UploadForm() {
  const [file, setFile] = useState<File | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<UploadResult | null>(null)

  async function handleUpload() {
    if (!file) return
    setLoading(true)
    setError('')
   setResult(null)

    const body = new FormData()
    body.append('file', file)

    try {
      const response = await fetch('/api/invoices/upload', { method: 'POST', body })
      const data = await response.json()
      if (!response.ok) {
        setError(typeof data.detail === 'string' ? data.detail : 'Upload failed')
        return
      }
      setResult(data as UploadResult)
    } catch {
      setError('Upload failed. Is the backend running?')
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="mt-6 space-y-3">
      <input
        type="file"
        accept=".pdf,.png,.jpg,.jpeg"
        disabled={loading}
        onChange={(event) => {
          setFile(event.target.files?.[0] ?? null)
          setError('')
          setResult(null)
        }}
        className="block w-full rounded border p-2"
      />
      <button
        onClick={handleUpload}
        disabled={!file || loading}
        className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
      >
        {loading ? 'Reading invoice…' : 'Upload invoice'}
      </button>
      {!file && <p>No file selected.</p>}
      {error && <p className="text-red-600">{error}</p>}
      {result && <InvoiceResult result={result} />}
    </section>
  )
}

export default UploadForm