import { createContext, ReactNode, useContext, useEffect, useState } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { api, corte, TOKEN_KEY } from './api'
import type { User } from './types'

interface Ctx {
  user: User | null; ready: boolean; can: (p: string) => boolean
  fecha: string; setFecha: (f: string) => void; esHoy: boolean; irAHoy: () => void
  hora: string | null; setHora: (h: string | null) => void
  login: (u: string, p: string) => Promise<void>; logout: () => void
}
const AuthCtx = createContext<Ctx>(null as unknown as Ctx)
export const useAuth = () => useContext(AuthCtx)
export const hoyISO = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)
  const [fecha, setFechaState] = useState(hoyISO())
  const [hoy, setHoy] = useState(hoyISO())
  const [hora, setHoraState] = useState<string | null>(null)   // null = automática
  const setHora = (h: string | null) => { corte.hora = h; setHoraState(h) }
  const [auto, setAuto] = useState(true)   // sigue 'hoy' mientras el usuario no elija otra fecha
  const setFecha = (f: string) => { setFechaState(f); setAuto(f === hoyISO()) }
  const irAHoy = () => { setFechaState(hoyISO()); setAuto(true); setHora(null) }
  useEffect(() => {
    const t = setInterval(() => { const h = hoyISO(); setHoy(h); if (auto) setFechaState(h) }, 30000)   // cruza la medianoche sin recargar
    return () => clearInterval(t)
  }, [auto])

  useEffect(() => {
    if (!sessionStorage.getItem(TOKEN_KEY)) return setReady(true)
    api.get('/auth/me').then((r) => setUser(r.data)).catch(() => sessionStorage.removeItem(TOKEN_KEY)).finally(() => setReady(true))
  }, [])

  const login = async (username: string, password: string) => {
    const r = await api.post('/auth/login', { username, password })
    sessionStorage.setItem(TOKEN_KEY, r.data.access_token)
    setUser(r.data.user)
  }
  const logout = () => { sessionStorage.removeItem(TOKEN_KEY); setUser(null) }
  const can = (p: string) => !!user?.permisos.includes(p)
  return <AuthCtx.Provider value={{ user, ready, can, fecha, setFecha, esHoy: fecha === hoy && hora === null, irAHoy, hora, setHora, login, logout }}>{children}</AuthCtx.Provider>
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth()
  const loc = useLocation()
  if (!ready) return null
  return user ? <>{children}</> : <Navigate to="/login" state={{ from: loc.pathname }} replace />
}
