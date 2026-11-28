import axios, { AxiosError } from 'axios'

export const TOKEN_KEY = 'osoftic_token'
const BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '')
export const api = axios.create({ baseURL: `${BASE}/api` })

/** Hora de corte elegida por el usuario (null = automática: ahora si es hoy, inicio del día si es otra fecha). */
export const corte: { hora: string | null } = { hora: null }

api.interceptors.request.use((cfg) => {
  const t = sessionStorage.getItem(TOKEN_KEY)
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  const u = cfg.url ?? ''
  if (corte.hora && !u.startsWith('/formaciones') && !u.startsWith('/export/formacion') && !u.startsWith('/auth') && !u.startsWith('/archivo')) {
    cfg.params = { ...(cfg.params ?? {}) }
    if (cfg.params.hora === undefined) cfg.params.hora = corte.hora
  }
  return cfg
})
api.interceptors.response.use(
  (r) => r,
  (e: AxiosError) => {
    const code = (e.response?.data as { code?: string } | undefined)?.code
    if (e.response?.status === 401 && !e.config?.url?.includes('/auth/login')) {
      sessionStorage.removeItem(TOKEN_KEY)
      window.location.href = '/login'
    } else if (e.response?.status === 409 && code === 'sin_archivo' && window.location.pathname !== '/archivo') {
      window.location.href = '/archivo'  // servidor reiniciado o sin Excel: pedir la carga
    }
    return Promise.reject(e)
  },
)

export function errMsg(e: unknown): string {
  const ax = e as AxiosError<{ detail?: unknown }>
  const d = ax.response?.data?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x: any) => x.msg ?? JSON.stringify(x)).join('; ')
  if (ax.code === 'ERR_NETWORK') return 'No se pudo conectar con el servidor'
  return ax.message || 'Error desconocido'
}
export const isConflict = (e: unknown) => (e as AxiosError).response?.status === 409

export async function download(url: string, params: Record<string, unknown>, fallback: string) {
  const r = await api.get(url, { params, responseType: 'blob' })
  const m = /filename="?([^"]+)"?/.exec(r.headers['content-disposition'] ?? '')
  const a = document.createElement('a')
  a.href = URL.createObjectURL(r.data)
  a.download = m?.[1] ?? fallback
  a.click()
  URL.revokeObjectURL(a.href)
}
