import { useEffect, useState } from 'react'
import { Alert, Box, Button, Divider, Drawer, IconButton, TextField, Typography } from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import { api, errMsg, isConflict } from '../api'
import { useAuth } from '../auth'
import type { Funcionario } from '../types'
import { EstadoChip, fmtFecha } from './ui'

const FECHAS = ['NACIMIENTO', 'INICIO NOVEDAD', 'PRESENTACIÓN']
const BLOQ = ['No.']
const NOVEDAD_COLS = ['NOVEDAD', 'INICIO NOVEDAD', 'DIAS NOVEDAD', 'PRESENTACIÓN']

interface Props { f: Funcionario | null; columnas: string[]; onClose: () => void; onSaved: (f: Funcionario) => void }

/** Detalle y edición de un funcionario con las columnas REALES del Excel. Solo se envían los campos modificados. */
export default function FuncionarioDrawer({ f, columnas, onClose, onSaved }: Props) {
  const { can, fecha } = useAuth()
  const [vals, setVals] = useState<Record<string, string>>({})
  const [err, setErr] = useState(''); const [ok, setOk] = useState(''); const [busy, setBusy] = useState(false)
  const editable = can('editar')

  useEffect(() => {
    if (!f) return
    setVals(Object.fromEntries(columnas.map((c) => [c, f.datos[c] == null ? '' : String(f.datos[c])])))
    setErr(''); setOk('')
  }, [f, columnas])

  const cambios = f ? columnas.filter((c) => (vals[c] ?? '') !== (f.datos[c] == null ? '' : String(f.datos[c]))) : []

  const guardar = async () => {
    if (!f) return
    setBusy(true); setErr(''); setOk('')
    try {
      const body = Object.fromEntries(cambios.map((c) => [c, vals[c] === '' ? null : vals[c]]))
      const r = await api.patch(`/personal/${encodeURIComponent(f.id)}`, { version: f.version, cambios: body }, { params: { fecha } })
      setOk(`${r.data.cambios} campo(s) actualizado(s) y registrados en auditoría`)
      onSaved(r.data.funcionario)
    } catch (e) { setErr(isConflict(e) ? 'Otro usuario modificó este registro. Cierre y reabra para ver la versión actual.' : errMsg(e)) }
    finally { setBusy(false) }
  }

  return (
    <Drawer anchor="right" open={!!f} onClose={onClose} PaperProps={{ sx: { width: { xs: '100%', sm: 520 } } }}>
      {f && (
        <Box sx={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
          <Box sx={{ p: 2.5, display: 'flex', gap: 1, alignItems: 'flex-start' }}>
            <Box sx={{ flex: 1 }}>
              <Typography variant="h6">{f.datos['APELLIDOS Y NOMBRES']}</Typography>
              <Typography color="text.secondary" sx={{ fontSize: 13 }}>{f.datos['GR']} · CC {f.datos['CÉDULA']} · {f.datos['GRUPO'] ?? 'sin grupo'}</Typography>
              <Box sx={{ mt: 1, display: 'flex', gap: 1, alignItems: 'center' }}>
                <EstadoChip n={f.novedad} disponible={f.disponible} />
                {f.novedad.texto && <Typography sx={{ fontSize: 13 }}>{f.novedad.texto}{f.novedad.fin ? ` · hasta ${fmtFecha(f.novedad.fin)}` : ''}</Typography>}
              </Box>
            </Box>
            <IconButton onClick={onClose}><CloseIcon /></IconButton>
          </Box>
          <Divider />
          <Box sx={{ p: 2.5, overflow: 'auto', flex: 1, display: 'grid', gap: 1.6, alignContent: 'start' }}>
            {err && <Alert severity="error">{err}</Alert>}
            {ok && <Alert severity="success">{ok}</Alert>}
            {columnas.map((c) => (
              <TextField key={c} size="small" label={c} value={vals[c] ?? ''} type={FECHAS.includes(c) ? 'date' : 'text'}
                InputLabelProps={FECHAS.includes(c) ? { shrink: true } : undefined}
                onChange={(e) => setVals((v) => ({ ...v, [c]: e.target.value }))} disabled={!editable || BLOQ.includes(c)}
                sx={NOVEDAD_COLS.includes(c) ? { '& .MuiOutlinedInput-root': { bgcolor: 'action.hover' } } : undefined}
                helperText={cambios.includes(c) ? 'Modificado' : undefined} />
            ))}
          </Box>
          {editable && (
            <Box sx={{ p: 2, borderTop: 1, borderColor: 'divider', display: 'flex', gap: 1, justifyContent: 'flex-end' }}>
              <Button onClick={onClose}>Cerrar</Button>
              <Button variant="contained" disabled={!cambios.length || busy} onClick={guardar}>Guardar {cambios.length ? `(${cambios.length})` : ''}</Button>
            </Box>
          )}
        </Box>
      )}
    </Drawer>
  )
}
