import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { uploadInvoice } from './api'

function UploadForm() {
  const [file, setFile] = useState<File | null>(null)
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const upload = useMutation({
    mutationFn: uploadInvoice,
    onSuccess: (invoice) => {
      queryClient.invalidateQueries({ queryKey: ['invoices'] })
      queryClient.invalidateQueries({ queryKey: ['dashboard'] })
      navigate(`/invoices/${invoice.id}`)
    },
  })

  return (
    <section className="space-y-3">
      <h2 className="text-xl font-bold">Upload an invoice</h2>
      <input
        type="file"
        accept=".pdf,.png,.jpg,.jpeg"
        disabled={upload.isPending}
        onChange={(event) => {
          setFile(event.target.files?.[0] ?? null)
          upload.reset()
        }}
        className="block w-full rounded border p-2"
      />
      <button
        onClick={() => file && upload.mutate(file)}
        disabled={!file || upload.isPending}
        className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
      >
        {upload.isPending ? 'Reading invoice…' : 'Upload invoice'}
      </button>
      {!file && <p className="text-sm">PDF, PNG or JPEG, up to 10 MB.</p>}
      {upload.isError && <p className="text-red-600">{upload.error.message}</p>}
    </section>
  )
}

export default UploadForm
