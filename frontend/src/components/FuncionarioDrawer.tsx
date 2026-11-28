import { useEffect, useState } from 'react'
import { Alert, Chip, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, Divider, Drawer, IconButton, TextField, Typography } from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import { api, errMsg, isConflict } from '../api'
import { useAuth } from '../auth'
import type { Funcionario } from '../types'
import { EstadoChip, fmtFecha } from './ui'

const FECHAS = ['NACIMIENTO']
const FECHA_HORA = ['INICIO NOVEDAD', 'PRESENTACIÓN']        // admiten hora (permisos por horas)
const aLocal = (s: string) => (s && s.length === 10 ? `${s}T00:00` : s)          // 2026-11-28 -> 2026-11-28T00:00 (para el campo)
const deLocal = (s: string) => (s.endsWith('T00:00') ? s.slice(0, 10) : s)
const BLOQ = ['No.']
const NOVEDAD_COLS = ['NOVEDAD', 'INICIO NOVEDAD', 'DIAS NOVEDAD', 'PRESENTACIÓN']

interface Props { f: Funcionario | null; columnas: string[]; onClose: () => void; onSaved: (f: Funcionario) => void; onDeleted?: () => void }

/** Detalle y edición de un funcionario con las columnas REALES del Excel. Solo se envían los campos modificados. */
export default function FuncionarioDrawer({ f, columnas, onClose, onSaved, onDeleted }: Props) {
  const { can, fecha } = useAuth()
  const [vals, setVals] = useState<Record<string, string>>({})
  const [err, setErr] = useState(''); const [ok, setOk] = useState(''); const [busy, setBusy] = useState(false)
  const editable = can('editar')
  const [dlg, setDlg] = useState<'baja' | 'eliminar' | null>(null)
  const [motivo, setMotivo] = useState(''); const [conf, setConf] = useState('')
  const baja = async (reactivar = false) => {
    if (!f) return
    setBusy(true); setErr('')
    try {
      const r = reactivar ? await api.post(`/personal/${encodeURIComponent(f.id)}/reactivar`, null, { params: { fecha } }) : await api.post(`/personal/${encodeURIComponent(f.id)}/desactivar`, { motivo }, { params: { fecha } })
      setDlg(null); setMotivo(''); onSaved(r.data.funcionario)
    } catch (e) { setErr(errMsg(e)) } finally { setBusy(false) }
  }
  const eliminar = async () => {
    if (!f) return
    setBusy(true); setErr('')
    try { await api.delete(`/personal/${encodeURIComponent(f.id)}`, { params: { version: f.version } }); setDlg(null); setConf(''); onDeleted?.() }
    catch (e) { setErr(isConflict(e) ? 'Otro usuario modificó este registro. Cierre y reabra para ver la versión actual.' : errMsg(e)); setDlg(null) } finally { setBusy(false) }
  }

  useEffect(() => {
    if (!f) return
    setVals(Object.fromEntries(columnas.map((c) => [c, f.datos[c] == null ? '' : FECHA_HORA.includes(c) ? aLocal(String(f.datos[c])) : String(f.datos[c])])))
    setErr(''); setOk('')
  }, [f, columnas])

  const original = (c: string) => (f?.datos[c] == null ? '' : FECHA_HORA.includes(c) ? aLocal(String(f?.datos[c])) : String(f?.datos[c]))
  const cambios = f ? columnas.filter((c) => (vals[c] ?? '') !== original(c)) : []

  const guardar = async () => {
    if (!f) return
    setBusy(true); setErr(''); setOk('')
    try {
      const body = Object.fromEntries(cambios.map((c) => [c, vals[c] === '' ? null : FECHA_HORA.includes(c) ? deLocal(vals[c]) : vals[c]]))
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
                {f.activo === false ? <Chip size="small" color="default" label={`Inactivo · ${f.baja?.motivo ?? ''}`} /> : <EstadoChip n={f.novedad} disponible={f.disponible} />}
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
              <TextField key={c} size="small" label={c} value={vals[c] ?? ''} type={FECHAS.includes(c) ? 'date' : FECHA_HORA.includes(c) ? 'datetime-local' : 'text'}
                InputLabelProps={FECHAS.includes(c) || FECHA_HORA.includes(c) ? { shrink: true } : undefined}
                onChange={(e) => setVals((v) => ({ ...v, [c]: e.target.value }))} disabled={!editable || BLOQ.includes(c)}
                sx={NOVEDAD_COLS.includes(c) ? { '& .MuiOutlinedInput-root': { bgcolor: 'action.hover' } } : undefined}
                helperText={cambios.includes(c) ? 'Modificado' : undefined} />
            ))}
          </Box>
          {(editable || can('personal')) && (
            <Box sx={{ p: 2, borderTop: 1, borderColor: 'divider', display: 'flex', gap: 1, flexWrap: 'wrap' }}>
              {can('personal') && (f.activo === false
                ? <Button color="success" onClick={() => baja(true)} disabled={busy}>Reactivar</Button>
                : <Button color="warning" onClick={() => setDlg('baja')}>Desactivar</Button>)}
              {can('eliminar_personal') && <Button color="error" onClick={() => setDlg('eliminar')}>Eliminar…</Button>}
              <Box sx={{ flex: 1 }} />
              <Button onClick={onClose}>Cerrar</Button>
              {editable && <Button variant="contained" disabled={!cambios.length || busy} onClick={guardar}>Guardar {cambios.length ? `(${cambios.length})` : ''}</Button>}
            </Box>
          )}
          <Dialog open={dlg === 'baja'} onClose={() => setDlg(null)} fullWidth maxWidth="xs">
            <DialogTitle>Desactivar funcionario</DialogTitle>
            <DialogContent sx={{ display: 'grid', gap: 2, pt: '10px !important' }}>
              <Typography sx={{ fontSize: 14 }}>{f.datos['GR']} {f.datos['APELLIDOS Y NOMBRES']} dejará de contarse en los partes, listados y formaciones. <b>El Excel no se modifica</b> y puede reactivarlo cuando quiera.</Typography>
              <TextField autoFocus label="Motivo (traslado, retiro, comisión de estudios…)" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
            </DialogContent>
            <DialogActions sx={{ p: 2 }}><Button onClick={() => setDlg(null)}>Cancelar</Button><Button variant="contained" color="warning" disabled={!motivo.trim() || busy} onClick={() => baja(false)}>Desactivar</Button></DialogActions>
          </Dialog>
          <Dialog open={dlg === 'eliminar'} onClose={() => setDlg(null)} fullWidth maxWidth="xs">
            <DialogTitle>Eliminar definitivamente</DialogTitle>
            <DialogContent sx={{ display: 'grid', gap: 2, pt: '10px !important' }}>
              <Alert severity="error">Se borrará la fila de <b>{f.datos['APELLIDOS Y NOMBRES']}</b> del Excel; las siguientes suben un lugar. No se puede deshacer desde la aplicación (queda un respaldo previo del archivo y el detalle en auditoría). Si solo se fue o está de baja, use <b>Desactivar</b>.</Alert>
              <TextField label={`Escriba la cédula (${f.datos['CÉDULA']}) para confirmar`} value={conf} onChange={(e) => setConf(e.target.value)} />
            </DialogContent>
            <DialogActions sx={{ p: 2 }}><Button onClick={() => setDlg(null)}>Cancelar</Button><Button variant="contained" color="error" disabled={conf.trim() !== String(f.datos['CÉDULA']) || busy} onClick={eliminar}>Eliminar</Button></DialogActions>
          </Dialog>
        </Box>
      )}
    </Drawer>
  )
}
