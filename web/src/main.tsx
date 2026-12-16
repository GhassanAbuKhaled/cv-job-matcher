import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import App from './App.tsx'
import { Providers } from './Providers'

async function start() {
  // Dev-only fake backend (screenshots). The condition is false at build time, so the
  // mock is not in the production bundle.
  if (import.meta.env.DEV && import.meta.env.VITE_MOCK === 'on') {
    const { installMock, scenarioFromUrl } = await import('./lib/mock')
    installMock(scenarioFromUrl())
  }
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <Providers>
        <App />
      </Providers>
    </StrictMode>,
  )
}

void start()
