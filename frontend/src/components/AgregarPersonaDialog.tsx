import { useEffect, useState } from 'react'
import { Alert, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, InputAdornment, List, ListItemButton, ListItemText, TextField, Typography } from '@mui/material'
import SearchIcon from '@mui/icons-material/Search'
import { api, errMsg } from '../api'
import { useAuth } from '../auth'
import { useMovil } from '../responsive'
import type { Funcionario } from '../types'
import { EstadoChip } from './ui'

interface Props { open: boolean; onClose: () => void; onPick: (f: Funcionario) => Promise<void> | void; yaEnLista: Set<string>; fechaFormacion: string; horaFormacion?: string }

/** Busca a cualquier funcionario (activo) y lo suma a la formación y a su parte como presente. */
export default function AgregarPersonaDialog({ open, onClose, onPick, yaEnLista, fechaFormacion, horaFormacion }: Props) {
  const { fecha: _f } = useAuth()
  const [q, setQ] = useState(''); const [res, setRes] = useState<Funcionario[]>([]); const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  useEffect(() => { if (open) { setQ(''); setRes([]); setErr('') } }, [open])
  useEffect(() => {
    if (!open || q.trim().length < 2) { setRes([]); return }
    const t = setTimeout(() => {
      setBusy(true)
      api.get('/personal', { params: { q: q.trim(), size: 25, fecha: fechaFormacion, hora: horaFormacion } }).then((r) => { setRes(r.data.items); setErr('') }).catch((e) => setErr(errMsg(e))).finally(() => setBusy(false))
    }, 250)
    return () => clearTimeout(t)
  }, [q, open, fechaFormacion, horaFormacion])

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm" fullScreen={useMovil()}>
      <DialogTitle>Agregar a la formación a quien llegó</DialogTitle>
      <DialogContent sx={{ pt: '10px !important' }}>
        <Typography color="text.secondary" sx={{ fontSize: 13, mb: 1.5 }}>Busque por nombre, cédula o grado. Se suma como <b>presente</b> y entra en el parte de presentes y en el de «llegaron sin estar previstos».</Typography>
        <TextField autoFocus fullWidth size="small" placeholder="Nombre o cédula" value={q} onChange={(e) => setQ(e.target.value)}
          InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment>, endAdornment: busy ? <CircularProgress size={18} /> : null }} />
        {err && <Alert severity="error" sx={{ mt: 1 }}>{err}</Alert>}
        <List dense sx={{ mt: 1, maxHeight: 360, overflow: 'auto' }}>
          {res.map((f) => {
            const ya = yaEnLista.has(f.id)
            return (
              <ListItemButton key={f.id} onClick={async () => { await onPick(f); onClose() }} sx={{ borderRadius: 1 }}>
                <ListItemText primary={<Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}><b>{String(f.datos['GR'])}</b>{String(f.datos['APELLIDOS Y NOMBRES'])}</Box>}
                  secondary={`CC ${f.datos['CÉDULA']} · ${f.datos['GRUPO'] ?? 'sin grupo'} · turno ${f.datos['T. DESCANSO'] ?? '—'}`} />
                {ya && <Chip size="small" label="ya está en la lista (se marca presente)" sx={{ mr: 1 }} />}
                <EstadoChip n={f.novedad} />
              </ListItemButton>)
          })}
          {q.trim().length >= 2 && !busy && !res.length && <Typography color="text.secondary" sx={{ p: 2, textAlign: 'center' }}>Sin resultados</Typography>}
        </List>
      </DialogContent>
      <DialogActions sx={{ p: 2 }}><Button onClick={onClose}>Cancelar</Button></DialogActions>
    </Dialog>
  )
}
