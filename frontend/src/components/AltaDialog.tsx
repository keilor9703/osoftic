import { useEffect, useState } from 'react'
import { Alert, Autocomplete, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, Accordion, AccordionSummary, AccordionDetails, TextField, Typography } from '@mui/material'
import ExpandMoreIcon from '@mui/icons-material/ExpandMore'
import { api, errMsg } from '../api'
import { useAuth } from '../auth'
import { useMovil } from '../responsive'
import type { Facetas } from '../types'

const FECHAS = ['NACIMIENTO', 'INICIO NOVEDAD', 'PRESENTACIÓN']
const NO_EDITAR = ['No.']
const PRINCIPALES = ['GR', 'APELLIDOS Y NOMBRES', 'CÉDULA', 'CELULAR', 'CORREO_ELECTRONICO', 'GRUPO', 'T. DESCANSO', 'APTITUD']
const NOVEDAD = ['NOVEDAD', 'INICIO NOVEDAD', 'DIAS NOVEDAD', 'PRESENTACIÓN']

interface Props { open: boolean; fac: Facetas | null; onClose: () => void; onCreated: () => void }

/** Agrega un funcionario al Excel con sus columnas reales (acción explícita). */
export default function AltaDialog({ open, fac, onClose, onCreated }: Props) {
  const { fecha } = useAuth()
  const [v, setV] = useState<Record<string, string>>({})
  const [err, setErr] = useState(''); const [avisos, setAvisos] = useState<string[]>([]); const [busy, setBusy] = useState(false)
  useEffect(() => { if (open) { setV({}); setErr(''); setAvisos([]) } }, [open])
  const set = (k: string, x: string) => setV((o) => ({ ...o, [k]: x }))
  const opts = (k: 'grado' | 'grupo' | 'turno' | 'aptitud') => (fac?.[k] ?? []).map((o) => o.valor)
  const otras = (fac?.columnas ?? []).filter((c) => !PRINCIPALES.includes(c) && !NO_EDITAR.includes(c) && !NOVEDAD.includes(c))
  const lista = (k: string, label: string, o: string[], req = false) => (
    <Autocomplete freeSolo options={o} value={v[k] ?? ''} onInputChange={(_, x) => set(k, x)} size="small"
      renderInput={(p) => <TextField {...p} label={label} required={req} />} />
  )

  const guardar = async () => {
    setBusy(true); setErr('')
    try {
      const r = await api.post('/personal', { datos: v }, { params: { fecha } })
      if (r.data.avisos?.length) { setAvisos(r.data.avisos) }
      onCreated()
      if (!r.data.avisos?.length) onClose()
    } catch (e) { setErr(errMsg(e)) } finally { setBusy(false) }
  }
  const campo = (k: string) => <TextField key={k} size="small" label={k} value={v[k] ?? ''} type={FECHAS.includes(k) ? 'date' : 'text'}
    InputLabelProps={FECHAS.includes(k) ? { shrink: true } : undefined} onChange={(e) => set(k, e.target.value)} />

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm" fullScreen={useMovil()}>
      <DialogTitle>Agregar funcionario</DialogTitle>
      <DialogContent sx={{ display: 'grid', gap: 1.6, pt: '10px !important' }}>
        {err && <Alert severity="error">{err}</Alert>}
        {avisos.map((a) => <Alert key={a} severity="warning" action={<Button size="small" onClick={onClose}>Cerrar</Button>}>{a}</Alert>)}
        <Typography color="text.secondary" sx={{ fontSize: 13 }}>Se agrega una fila al final del Excel con el mismo formato; las columnas no cambian. Obligatorios: grado, nombre y cédula.</Typography>
        <Box sx={{ display: 'grid', gap: 1.6, gridTemplateColumns: { sm: '1fr 2fr' } }}>
          {lista('GR', 'Grado', opts('grado'), true)}
          <TextField size="small" required label="Apellidos y nombres" value={v['APELLIDOS Y NOMBRES'] ?? ''} onChange={(e) => set('APELLIDOS Y NOMBRES', e.target.value)} />
        </Box>
        <Box sx={{ display: 'grid', gap: 1.6, gridTemplateColumns: { sm: '1fr 1fr' } }}>
          <TextField size="small" required label="Cédula" value={v['CÉDULA'] ?? ''} inputProps={{ inputMode: 'numeric' }} onChange={(e) => set('CÉDULA', e.target.value.replace(/\D/g, ''))} />
          <TextField size="small" label="Celular" value={v['CELULAR'] ?? ''} inputProps={{ inputMode: 'numeric' }} onChange={(e) => set('CELULAR', e.target.value.replace(/\D/g, ''))} />
        </Box>
        <TextField size="small" label="Correo electrónico" value={v['CORREO_ELECTRONICO'] ?? ''} onChange={(e) => set('CORREO_ELECTRONICO', e.target.value)} />
        <Box sx={{ display: 'grid', gap: 1.6, gridTemplateColumns: { sm: '1fr 1fr 1fr' } }}>
          {lista('GRUPO', 'Grupo', opts('grupo'))}
          {lista('T. DESCANSO', 'Turno de descanso', opts('turno'))}
          {lista('APTITUD', 'Aptitud', opts('aptitud'))}
        </Box>
        <Accordion disableGutters variant="outlined"><AccordionSummary expandIcon={<ExpandMoreIcon />}>Más datos (opcionales)</AccordionSummary>
          <AccordionDetails sx={{ display: 'grid', gap: 1.4, gridTemplateColumns: { sm: '1fr 1fr' } }}>{otras.map(campo)}</AccordionDetails></Accordion>
      </DialogContent>
      <DialogActions sx={{ p: 2 }}><Button onClick={onClose}>Cancelar</Button>
        <Button variant="contained" color="secondary" disabled={busy || !v['GR'] || !v['APELLIDOS Y NOMBRES'] || !v['CÉDULA']} onClick={guardar}>Agregar</Button></DialogActions>
    </Dialog>
  )
}
