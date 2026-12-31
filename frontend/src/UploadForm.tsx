import { useState } from 'react'

function UploadForm() {
  const [file, setFile] = useState<File | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  async function handleUpload() {
    if (!file) return
    setLoading(true)
    setError('')
    setMessage('')

    const body = new FormData()
    body.append('file', file)

    try {
      const response = await fetch('/api/invoices/upload', { method: 'POST', body })
      const data = await response.json()
      if (!response.ok) {
        setError(typeof data.detail === 'string' ? data.detail : 'Upload failed')
        return
      }
      setMessage(`Uploaded ${data.filename}`)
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
          setMessage('')
        }}
        className="block w-full rounded border p-2"
      />
      <button
        onClick={handleUpload}
        disabled={!file || loading}
        className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
      >
        {loading ? 'Uploading…' : 'Upload invoice'}
      </button>
      {!file && <p>No file selected.</p>}
      {error && <p className="text-red-600">{error}</p>}
      {message && <p className="text-green-700">{message}</p>}
    </section>
  )
}

export default UploadForm