import { useCallback, useEffect, useRef, useState } from 'react'

import { api } from '../services/api'

interface Result<T> {
  data: T | null
  error: string
  reload: () => Promise<void>
}

/** Loads an address and, with a number of milliseconds, keeps it up to date. */
export function useApi<T>(path: string | null, every = 0): Result<T> {
  const [state, setState] = useState<{ path: string | null; data: T | null; error: string }>({ path, data: null, error: '' })
  const current = useRef(path)

  const reload = useCallback(async () => {
    if (!path) return
    try {
      const data = await api.get<T>(path)
      if (current.current === path) setState({ path, data, error: '' })
    } catch (error) {
      // The last known data stays visible next to the error.
      if (current.current === path) setState((old) => ({ path, data: old.path === path ? old.data : null, error: (error as Error).message }))
    }
  }, [path])

  useEffect(() => {
    current.current = path
    let timer = 0
    let active = true
    const tick = async () => {
      await reload()
      if (active && every) timer = window.setTimeout(tick, every)
    }
    void tick()
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [path, every, reload])

  const own = state.path === path
  return { data: own ? state.data : null, error: own ? state.error : '', reload }
}

/** Runs an action, shows that it is busy and keeps its error. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const run = useCallback(async (action: () => Promise<unknown>): Promise<boolean> => {
    setBusy(true)
    setError('')
    try {
      await action()
      return true
    } catch (problem) {
      setError((problem as Error).message)
      return false
    } finally {
      setBusy(false)
    }
  }, [])
  return { busy, error, run, setError }
}
