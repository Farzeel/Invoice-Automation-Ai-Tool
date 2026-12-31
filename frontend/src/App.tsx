import { useEffect, useState } from 'react'
import UploadForm from './UploadForm'

type ApiStatus = 'loading' | 'ok' | 'error'

function App() {
  const [status, setStatus] = useState<ApiStatus>('loading')

  useEffect(() => {
    async function checkHealth() {
      try {
        const response = await fetch('/api/health')
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        const data: { status: string } = await response.json()
        setStatus(data.status === 'ok' ? 'ok' : 'error')
      } catch {
        setStatus('error')
      }
    }
    checkHealth()
  }, [])

  return (
    <main className='mx-auto max-w-xl p-6'>
      <h1>BelegPilot</h1>
      {status === 'loading' && <p>Checking backend…</p>}
      {status === 'ok' && <p>✅ Backend is connected</p>}
      {status === 'error' && <p>❌ Backend is not reachable</p>}

      <UploadForm/>
    </main>
  )
}

export default App