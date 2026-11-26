import { createContext, ReactNode, useContext, useMemo, useState } from 'react'
import { ThemeProvider } from '@mui/material'
import { makeTheme, Mode } from './theme'

const KEY = 'osoftic_mode'
const Ctx = createContext<{ mode: Mode; toggle: () => void }>({ mode: 'light', toggle: () => {} })
export const useColorMode = () => useContext(Ctx)

function initial(): Mode {
  try {
    const s = localStorage.getItem(KEY)
    if (s === 'light' || s === 'dark') return s
  } catch { /* almacenamiento no disponible */ }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function ColorModeProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<Mode>(initial)
  const theme = useMemo(() => makeTheme(mode), [mode])
  const toggle = () => setMode((m) => {
    const n = m === 'light' ? 'dark' : 'light'
    try { localStorage.setItem(KEY, n) } catch { /* ignorar */ }
    return n
  })
  return <Ctx.Provider value={{ mode, toggle }}><ThemeProvider theme={theme}>{children}</ThemeProvider></Ctx.Provider>
}
