import { useEffect, useMemo, useState } from 'react'
import { Alert, Autocomplete, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, TextField, ToggleButton, ToggleButtonGroup, Typography } from '@mui/material'
import { api, errMsg, isConflict } from '../api'
import { useAuth } from '../auth'
import { useMovil } from '../responsive'
import type { Funcionario } from '../types'
import { fmtFecha } from './ui'

// aritmética de fechas en UTC puro: el resultado no depende de la zona horaria del navegador
const sumar = (ini: string, dias: number) => { const [y, m, d] = ini.split('-').map(Number); return new Date(Date.UTC(y, m - 1, d + dias)).toISOString().slice(0, 10) }
const NOMBRE = 'APELLIDOS Y NOMBRES'
const partes = (s?: string | null) => { const [f, h] = (s ?? '').split('T'); return { f: f ?? '', h: (h ?? '').slice(0, 5) } }
const junta = (f: string, h: string) => (f ? (h ? `${f}T${h}` : f) : '')

interface Props { inicioDefault?: string; open: boolean; onClose: () => void; onSaved: () => void; funcionario?: Funcionario | null; usados: string[] }

/** Registrar o modificar la novedad de un funcionario (acción explícita; recalcula partes al guardar). Admite horas. */
export default function NovedadDialog({ open, onClose, onSaved, funcionario, usados, inicioDefault }: Props) {
  const { fecha } = useAuth()
  const [f, setF] = useState<Funcionario | null>(funcionario ?? null)
  const [opts, setOpts] = useState<Funcionario[]>([])
  const [texto, setTexto] = useState(''); const [dias, setDias] = useState('')
  const [iF, setIF] = useState(''); const [iH, setIH] = useState(''); const [fF, setFF] = useState(''); const [fH, setFH] = useState('')
  const [modo, setModo] = useState<'dias' | 'horas'>('dias')
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!open) return
    setF(funcionario ?? null); setErr('')
    const n = funcionario?.novedad
    const i = partes(n?.inicio ?? inicioDefault), e = partes(n?.fin)
    setTexto(n?.texto ?? ''); setDias(n?.dias != null ? String(n.dias) : ''); setIF(i.f); setIH(i.h); setFF(e.f); setFH(e.h)
    setModo(i.h && e.h && i.f === e.f ? 'horas' : 'dias')     // un permiso por horas del mismo día se edita como tal
  }, [open, funcionario])

  // lo que realmente se guardará
  const calc = useMemo(() => {
    if (modo === 'horas') return { ini: junta(iF, iH), fin: junta(iF, fH), dias: '0' }
    const ini = junta(iF, iH)
    const fin = fF ? junta(fF, fH) : iF && dias !== '' && !isNaN(+dias) ? junta(sumar(iF, +dias), iH) : ''
    return { ini, fin, dias }
  }, [modo, iF, iH, fF, fH, dias])

  const resumen = (() => {
    const { ini, fin } = calc
    if (!ini) return <Typography variant="caption" color="text.secondary">Sin fecha de inicio la novedad rige desde ya, hasta que se finalice.</Typography>
    const a = partes(ini), b = partes(fin)
    if (modo === 'horas' || (a.h && b.h && a.f === b.f)) {
      if (!a.h || !b.h) return <Alert severity="warning" variant="outlined">Indique la hora «desde» y «hasta».</Alert>
      if (b.h <= a.h) return <Alert severity="error" variant="outlined">La hora «hasta» debe ser posterior a la hora «desde».</Alert>
      return <Alert severity="info" variant="outlined" sx={{ fontSize: 13 }}>La novedad cuenta el <b>{fmtFecha(a.f)}</b> de <b>{a.h}</b> a <b>{b.h}</b>. Fuera de ese horario el funcionario figura disponible (en una formación de las 10:00 no se esperaría; a las 18:00 sí).</Alert>
    }
    if (!fin || (!b.h && fin <= ini)) return <Alert severity="info" variant="outlined" sx={{ fontSize: 13 }}>Cuenta <b>todo el día {fmtFecha(a.f)}</b>{a.h ? ` desde las ${a.h}` : ''}; el funcionario se presenta al día siguiente.</Alert>
    const ult = b.h ? b.f : sumar(b.f, -1)
    return <Alert severity="info" variant="outlined" sx={{ fontSize: 13 }}>Cuenta desde <b>{fmtFecha(ini)}</b> hasta {b.h ? <>las <b>{fmtFecha(fin)}</b>, hora en que vuelve a estar disponible</> : <>el <b>{fmtFecha(ult)}</b> (último día). El <b>{fmtFecha(b.f)}</b> se presenta y ya figura disponible</>}.</Alert>
  })()

  const buscar = (q: string) => api.get('/personal', { params: { q, size: 15 } }).then((r) => setOpts(r.data.items))

  const guardar = async () => {
    if (!f) return setErr('Seleccione un funcionario')
    setBusy(true); setErr('')
    try {
      await api.put(`/novedades/${encodeURIComponent(f.id)}`,
        { version: f.version, texto, inicio: calc.ini || null, dias: calc.dias === '' ? null : +calc.dias, fin: calc.fin || null }, { params: { fecha } })
      onSaved(); onClose()
    } catch (e) { setErr(isConflict(e) ? 'El registro cambió mientras lo editaba. Cierre y vuelva a abrirlo para ver la versión actual.' : errMsg(e)) }
    finally { setBusy(false) }
  }

  const invalido = modo === 'horas' && (!iF || !iH || !fH || fH <= iH)
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm" fullScreen={useMovil()}>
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

        <ToggleButtonGroup exclusive size="small" value={modo} onChange={(_, v) => v && setModo(v)} fullWidth>
          <ToggleButton value="dias">Por días</ToggleButton>
          <ToggleButton value="horas">Por horas (el mismo día)</ToggleButton>
        </ToggleButtonGroup>

        {modo === 'horas' ? (
          <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: '1fr', sm: '1.4fr 1fr 1fr' } }}>
            <TextField label="Fecha" type="date" value={iF} onChange={(e) => setIF(e.target.value)} InputLabelProps={{ shrink: true }} />
            <TextField label="Desde" type="time" value={iH} onChange={(e) => setIH(e.target.value)} InputLabelProps={{ shrink: true }} />
            <TextField label="Hasta" type="time" value={fH} onChange={(e) => setFH(e.target.value)} InputLabelProps={{ shrink: true }} />
          </Box>
        ) : (
          <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: '1fr 1fr', sm: '1.4fr 1fr 1.4fr 1fr' } }}>
            <TextField label="Inicio" type="date" value={iF} onChange={(e) => setIF(e.target.value)} InputLabelProps={{ shrink: true }} />
            <TextField label="Hora (opc.)" type="time" value={iH} onChange={(e) => setIH(e.target.value)} InputLabelProps={{ shrink: true }} />
            <TextField label="Presentación (fin)" type="date" value={fF} onChange={(e) => setFF(e.target.value)} InputLabelProps={{ shrink: true }} />
            <TextField label="Hora (opc.)" type="time" value={fH} onChange={(e) => setFH(e.target.value)} InputLabelProps={{ shrink: true }} />
            <TextField label="Días" type="number" value={dias} onChange={(e) => setDias(e.target.value)} inputProps={{ min: 0 }}
              helperText={!fF && iF && dias !== '' && +dias >= 0 ? 'Se calcula la presentación' : ' '} sx={{ gridColumn: { sm: '1 / 3' } }} />
          </Box>
        )}
        {resumen}
      </DialogContent>
      <DialogActions sx={{ p: 2 }}>
        <Button onClick={onClose}>Cancelar</Button>
        <Button variant="contained" onClick={guardar} disabled={busy || !texto.trim() || !f || invalido}>Guardar</Button>
      </DialogActions>
    </Dialog>
  )
}
