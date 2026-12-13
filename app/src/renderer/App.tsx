import { useEffect, useState } from 'react'

export function App() {
  const [version, setVersion] = useState<string>('…')

  useEffect(() => {
    let active = true
    const loadVersion = async () => {
      try {
        const value = await window.skald?.getAppVersion()
        if (active) {
          setVersion(value ?? 'unknown')
        }
      } catch {
        if (active) {
          setVersion('unknown')
        }
      }
    }
    void loadVersion()
    return () => {
      active = false
    }
  }, [])

  return (
    <main className="skald-shell">
      <h1 className="skald-title">Skald</h1>
      <p className="skald-version">Version {version}</p>
    </main>
  )
}

export default App
