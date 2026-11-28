import { useEffect, useState } from 'react'
import { Alert, Autocomplete, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, TextField, Typography } from '@mui/material'
import { api, errMsg, isConflict } from '../api'
import { useAuth } from '../auth'
import type { Funcionario } from '../types'
import { fmtFecha } from './ui'

// aritmética de fechas en UTC puro: el resultado no depende de la zona horaria del navegador
const sumar = (ini: string, dias: number) => { const [y, m, d] = ini.split('-').map(Number); return new Date(Date.UTC(y, m - 1, d + dias)).toISOString().slice(0, 10) }
const NOMBRE = 'APELLIDOS Y NOMBRES'

interface Props { inicioDefault?: string; open: boolean; onClose: () => void; onSaved: () => void; funcionario?: Funcionario | null; usados: string[] }

/** Registrar o modificar la novedad de un funcionario (acción explícita; recalcula partes al guardar). */
export default function NovedadDialog({ open, onClose, onSaved, funcionario, usados, inicioDefault }: Props) {
  const { fecha } = useAuth()
  const [f, setF] = useState<Funcionario | null>(funcionario ?? null)
  const [opts, setOpts] = useState<Funcionario[]>([])
  const [texto, setTexto] = useState(''); const [inicio, setInicio] = useState(''); const [dias, setDias] = useState('')
  const [fin, setFin] = useState(''); const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!open) return
    setF(funcionario ?? null); setErr('')
    const n = funcionario?.novedad
    setTexto(n?.texto ?? ''); setInicio(n?.inicio ?? inicioDefault ?? ''); setDias(n?.dias != null ? String(n.dias) : ''); setFin(n?.fin ?? '')
  }, [open, funcionario])

  const calc = inicio && dias !== '' && !isNaN(+dias) ? sumar(inicio, +dias) : ''
  const finEf = fin || calc

  const buscar = (q: string) => api.get('/personal', { params: { q, size: 15 } }).then((r) => setOpts(r.data.items))

  const guardar = async () => {
    if (!f) return setErr('Seleccione un funcionario')
    setBusy(true); setErr('')
    try {
      await api.put(`/novedades/${encodeURIComponent(f.id)}`, { version: f.version, texto, inicio: inicio || null, dias: dias === '' ? null : +dias, fin: fin || null }, { params: { fecha } })
      onSaved(); onClose()
    } catch (e) { setErr(isConflict(e) ? 'El registro cambió mientras lo editaba. Cierre y vuelva a abrirlo para ver la versión actual.' : errMsg(e)) }
    finally { setBusy(false) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{funcionario?.novedad.texto ? 'Modificar novedad' : 'Registrar novedad'}</DialogTitle>
      <DialogContent sx={{ display: 'grid', gap: 2, pt: '10px !important' }}>
        {err && <Alert severity="error">{err}</Alert>}
        {funcionario ? (
          <Typography sx={{ fontWeight: 600 }}>{funcionario.datos['GR']} {funcionario.datos[NOMBRE]}</Typography>
        ) : (
          <Autocomplete options={opts} value={f} onChange={(_, v) => setF(v)} filterOptions={(x) => x} onInputChange={(_, v) => v.length > 1 && buscar(v)}
            getOptionLabel={(o) => `${o.datos['GR']} ${o.datos[NOMBRE]}`} isOptionEqualToValue={(a, b) => a.id === b.id}
            noOptionsText="Escriba al menos 2 letras del nombre o cédula" renderInput={(p) => <TextField {...p} label="Funcionario" autoFocus />} />
        )}
        <Autocomplete freeSolo options={usados} value={texto} onInputChange={(_, v) => setTexto(v)} renderInput={(p) => <TextField {...p} label="Novedad" helperText="Elija una existente o escriba una nueva" />} />
        <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: '1fr 1fr 1fr' }}>
          <TextField label="Inicio" type="date" value={inicio} onChange={(e) => setInicio(e.target.value)} InputLabelProps={{ shrink: true }} />
          <TextField label="Días" type="number" value={dias} onChange={(e) => setDias(e.target.value)} inputProps={{ min: 0 }} />
          <TextField label="Presentación (fin)" type="date" value={fin} onChange={(e) => setFin(e.target.value)} InputLabelProps={{ shrink: true }} helperText={!fin && calc ? `Se guardará ${fmtFecha(calc)}` : ' '} />
        </Box>
        {finEf
          ? <Alert severity="info" variant="outlined" sx={{ fontSize: 13 }}>Cuenta desde <b>{fmtFecha(inicio)}</b> hasta el <b>{fmtFecha(sumar(finEf, -1))}</b> (último día). El <b>{fmtFecha(finEf)}</b> el funcionario se presenta y ya figura disponible.</Alert>
          : <Typography variant="caption" color="text.secondary">Sin fecha de fin la novedad se considera vigente hasta que se finalice.</Typography>}
      </DialogContent>
      <DialogActions sx={{ p: 2 }}>
        <Button onClick={onClose}>Cancelar</Button>
        <Button variant="contained" onClick={guardar} disabled={busy || !texto.trim() || !f}>Guardar</Button>
      </DialogActions>
    </Dialog>
  )
}
