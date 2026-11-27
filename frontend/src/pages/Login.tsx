import { FormEvent, useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Alert, Box, Button, CircularProgress, TextField, Typography } from '@mui/material'
import { useAuth } from '../auth'
import ModeToggle from '../components/ModeToggle'
import { errMsg } from '../api'
import { C } from '../theme'

export default function Login() {
  const { login, user } = useAuth()
  const nav = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/'
  const [u, setU] = useState(''); const [p, setP] = useState('')
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)
  if (user) return <Navigate to={from} replace />

  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr('')
    try { await login(u, p); nav(from, { replace: true }) } catch (x) { setErr(errMsg(x)) } finally { setBusy(false) }
  }
  return (
    <Box sx={{ minHeight: '100vh', display: 'grid', gridTemplateColumns: { md: '1.1fr 1fr' }, bgcolor: 'background.default' }}>
      <Box sx={{ display: { xs: 'none', md: 'flex' }, flexDirection: 'column', justifyContent: 'center', p: 8, color: '#fff',
        background: `radial-gradient(900px 500px at 20% 10%, #1f4a73 0%, transparent 60%), linear-gradient(160deg, ${C.navy}, #0a1726)` }}>
        <Typography sx={{ fontSize: 56, fontWeight: 800, letterSpacing: 4 }}>OSOF<span style={{ color: C.gold }}>TIC</span></Typography>
        <Typography sx={{ fontSize: 18, opacity: 0.85, mt: 1, maxWidth: 460 }}>Sistema de gestión y control del personal de la Oficina de Tecnologías de la Información y las Comunicaciones.</Typography>
        <Box sx={{ mt: 6, fontFamily: '"JetBrains Mono", monospace', fontSize: 34, letterSpacing: 4, color: C.gold, opacity: 0.9 }}>00-000-00-0-00</Box>
        <Typography sx={{ opacity: 0.55, fontSize: 13, mt: 1 }}>El parte, siempre actualizado.</Typography>
      </Box>
      <Box sx={{ display: 'grid', placeItems: 'center', p: 3, position: 'relative' }}>
        <Box sx={{ position: 'absolute', top: 12, right: 12 }}><ModeToggle /></Box>
        <Box component="form" onSubmit={submit} sx={{ width: '100%', maxWidth: 380, display: 'grid', gap: 2 }}>
          <Typography variant="h5">Iniciar sesión</Typography>
          <Typography color="text.secondary" sx={{ mt: -1, fontSize: 14 }}>Acceso restringido al personal autorizado.</Typography>
          {err && <Alert severity="error">{err}</Alert>}
          <TextField label="Usuario" value={u} onChange={(e) => setU(e.target.value)} autoFocus required autoComplete="username" />
          <TextField label="Contraseña" type="password" value={p} onChange={(e) => setP(e.target.value)} required autoComplete="current-password" />
          <Button type="submit" variant="contained" size="large" disabled={busy} color="secondary">
            {busy ? <CircularProgress size={22} color="inherit" /> : 'Ingresar'}
          </Button>
          {(import.meta.env.DEV || import.meta.env.VITE_SHOW_DEMO === '1') && <Alert severity="info" variant="outlined" sx={{ fontSize: 12 }}>Demostración: <b>oficial</b> / oficial2026 · <b>admin</b> / osoftic2026 · <b>consulta</b> / consulta2026</Alert>}
        </Box>
      </Box>
    </Box>
  )
}
