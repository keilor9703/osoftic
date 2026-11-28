import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Autocomplete, Box, Button, Chip, IconButton, Tooltip, Dialog, DialogActions, DialogContent, DialogTitle, LinearProgress, Paper, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Typography } from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline'
import { api, errMsg } from '../api'
import { useMovil } from '../responsive'
import { useAuth, hoyISO } from '../auth'
import type { Facetas } from '../types'
import { ErrorBox } from '../components/ui'
import { C } from '../theme'

interface Fm { id: number; nombre: string; fecha: string; hora?: string; estado: string; esperados: number; presentes_esperados: number; presentes: number; creada_por: string }
const CAMPOS: [string, string][] = [['categoria', 'Categoría'], ['grado', 'Grado'], ['grupo', 'Grupo'], ['turno', 'Turno de descanso'], ['aptitud', 'Aptitud']]

export default function Formaciones() {
  const { can } = useAuth()
  const movil = useMovil()
  const nav = useNavigate()
  const [lista, setLista] = useState<Fm[]>([])
  const [fac, setFac] = useState<Facetas | null>(null)
  const [open, setOpen] = useState(false)
  const [nombre, setNombre] = useState(''); const [fecha, setFecha] = useState(hoyISO()); const [hora, setHora] = useState(() => new Date().toTimeString().slice(0, 5)); const [desc, setDesc] = useState('')
  const [filtros, setFiltros] = useState<Record<string, string[]>>({})
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)
  const [borrar, setBorrar] = useState<Fm | null>(null)
  const cargar = () => api.get('/formaciones').then((r) => setLista(r.data)).catch((e) => setErr(errMsg(e)))
  const eliminar = async () => {
    if (!borrar) return
    setBusy(true); setErr('')
    try { await api.delete(`/formaciones/${borrar.id}`); setBorrar(null); await cargar() } catch (e) { setErr(errMsg(e)); setBorrar(null) } finally { setBusy(false) }
  }

  useEffect(() => {
    api.get('/formaciones').then((r) => setLista(r.data)).catch((e) => setErr(errMsg(e)))
    api.get('/personal/facetas').then((r) => setFac(r.data)).catch(() => {})
  }, [])

  const crear = async () => {
    setBusy(true); setErr('')
    try { const r = await api.post('/formaciones', { nombre, fecha, hora, descripcion: desc || null, filtros }); nav(`/formaciones/${r.data.formacion.id}`) }
    catch (e) { setErr(errMsg(e)) } finally { setBusy(false) }
  }
  const opts = (k: string) => (fac?.[k as 'grado'] ?? []).map((o) => o.valor)
  const nombreOpc = (k: string, v: string) => (k === 'categoria' ? fac?.categoria.find((c) => c.valor === v)?.nombre ?? v : v)

  return (
    <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: 'minmax(0, 1fr)' }}>
      <ErrorBox msg={open ? '' : err} />
      <Box sx={{ display: 'flex', alignItems: { sm: 'center' }, gap: 2, flexDirection: { xs: 'column', sm: 'row' } }}>
        <Typography color="text.secondary" sx={{ flex: 1, fontSize: { xs: 13, sm: 16 } }}>Pase de lista en vivo para formaciones y actividades: se define quién debe llegar y se va marcando quién llegó.</Typography>
        {can('formacion') && <Button variant="contained" color="secondary" fullWidth={movil} startIcon={<AddIcon />} onClick={() => { setOpen(true); setErr('') }}>Nueva formación</Button>}
      </Box>
      {movil && (
        <Box sx={{ display: 'grid', gap: 1 }}>
          {lista.map((f) => (
            <Paper key={f.id} variant="outlined" onClick={() => nav(`/formaciones/${f.id}`)} sx={{ p: 1.6, borderColor: 'divider', cursor: 'pointer' }}>
              <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1 }}>
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Typography sx={{ fontWeight: 700 }}>{f.nombre}</Typography>
                  <Typography color="text.secondary" sx={{ fontSize: 13 }}>{f.fecha.split('-').reverse().join('/')} {f.hora ?? ''}</Typography>
                </Box>
                <Chip size="small" label={f.estado === 'abierta' ? 'En curso' : 'Cerrada'} color={f.estado === 'abierta' ? 'success' : 'default'} />
                {can('formacion') && <IconButton size="small" color="error" aria-label="Eliminar formación" onClick={(e) => { e.stopPropagation(); setBorrar(f) }}><DeleteOutlineIcon fontSize="small" /></IconButton>}
              </Box>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mt: 1.2 }}>
                <LinearProgress variant="determinate" value={f.esperados ? (100 * f.presentes_esperados) / f.esperados : 0} sx={{ flex: 1, height: 8, borderRadius: 4 }} />
                <Typography sx={{ fontSize: 12.5 }}>{f.presentes_esperados}/{f.esperados}</Typography>
              </Box>
              <Typography sx={{ fontSize: 13, mt: 0.6 }}>Faltan <b style={{ color: f.esperados - f.presentes_esperados ? C.red : C.green }}>{f.esperados - f.presentes_esperados}</b> · Presentes <b>{f.presentes}</b></Typography>
            </Paper>
          ))}
          {!lista.length && <Typography color="text.secondary" sx={{ py: 4, textAlign: 'center' }}>Aún no hay formaciones. Cree una para empezar a pasar lista.</Typography>}
        </Box>
      )}
      {!movil && <Paper variant="outlined" sx={{ borderColor: 'divider' }}>
        <TableContainer>
          <Table size="small">
            <TableHead><TableRow><TableCell>Formación</TableCell><TableCell>Fecha</TableCell><TableCell>Estado</TableCell><TableCell sx={{ minWidth: 220 }}>Han llegado (esperados)</TableCell><TableCell align="right">Faltan</TableCell><TableCell align="right">Presentes</TableCell>{can('formacion') && <TableCell />}</TableRow></TableHead>
            <TableBody>
              {lista.map((f) => (
                <TableRow key={f.id} hover sx={{ cursor: 'pointer' }} onClick={() => nav(`/formaciones/${f.id}`)}>
                  <TableCell sx={{ fontWeight: 600 }}>{f.nombre}</TableCell>
                  <TableCell>{f.fecha.split('-').reverse().join('/')} {f.hora ?? ''}</TableCell>
                  <TableCell><Chip size="small" label={f.estado === 'abierta' ? 'En curso' : 'Cerrada'} color={f.estado === 'abierta' ? 'success' : 'default'} /></TableCell>
                  <TableCell><Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                    <LinearProgress variant="determinate" value={f.esperados ? (100 * f.presentes_esperados) / f.esperados : 0} sx={{ flex: 1, height: 8, borderRadius: 4 }} />
                    <Typography sx={{ fontSize: 12 }}>{f.presentes_esperados}/{f.esperados}</Typography></Box></TableCell>
                  <TableCell align="right" sx={{ fontWeight: 700, color: f.esperados - f.presentes_esperados ? C.red : C.green }}>{f.esperados - f.presentes_esperados}</TableCell>
                  <TableCell align="right">{f.presentes}</TableCell>
                  {can('formacion') && <TableCell align="right"><Tooltip title="Eliminar formación"><IconButton size="small" color="error" onClick={(e) => { e.stopPropagation(); setBorrar(f) }}><DeleteOutlineIcon fontSize="small" /></IconButton></Tooltip></TableCell>}
                </TableRow>
              ))}
              {!lista.length && <TableRow><TableCell colSpan={7} align="center" sx={{ py: 6, color: 'text.secondary' }}>Aún no hay formaciones. Cree una para empezar a pasar lista.</TableCell></TableRow>}
            </TableBody>
          </Table>
        </TableContainer>
      </Paper>}

      <Dialog open={!!borrar} onClose={() => setBorrar(null)} fullWidth maxWidth="xs">
        <DialogTitle>Eliminar formación</DialogTitle>
        <DialogContent>
          <Typography sx={{ fontSize: 14 }}>Se eliminará «<b>{borrar?.nombre}</b>» con todas sus marcas de llegada ({borrar?.presentes ?? 0} presentes). No se puede deshacer. Las novedades y el personal no se tocan.</Typography>
        </DialogContent>
        <DialogActions sx={{ p: 2 }}><Button onClick={() => setBorrar(null)}>Cancelar</Button><Button variant="contained" color="error" disabled={busy} onClick={eliminar}>Eliminar</Button></DialogActions>
      </Dialog>

      <Dialog open={open} onClose={() => setOpen(false)} fullWidth maxWidth="sm" fullScreen={movil}>
        <DialogTitle>Nueva formación</DialogTitle>
        <DialogContent sx={{ display: 'grid', gap: 2, pt: '10px !important' }}>
          <ErrorBox msg={err} />
          <TextField label="Nombre de la actividad" placeholder="Formación sábado — turno B" value={nombre} onChange={(e) => setNombre(e.target.value)} autoFocus />
          <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: '1.6fr 1fr' }}>
            <TextField label="Fecha" type="date" value={fecha} onChange={(e) => setFecha(e.target.value)} InputLabelProps={{ shrink: true }} />
            <TextField label="Hora de la formación" type="time" value={hora} onChange={(e) => setHora(e.target.value)} InputLabelProps={{ shrink: true }} />
          </Box>
          <Typography color="text.secondary" sx={{ fontSize: 12.5, mt: -1 }}>Las novedades se evalúan a esa fecha y hora: un permiso de 07:00 a 17:00 excluye a quien tiene una formación a las 10:00, pero no a las 18:00. Quien regrese antes figura como esperado.</Typography>
          <TextField label="Descripción (opcional)" value={desc} onChange={(e) => setDesc(e.target.value)} />
          <Typography sx={{ fontWeight: 600, fontSize: 14 }}>¿Quiénes forman? (los filtros se combinan; vacío = toda la oficina)</Typography>
          {CAMPOS.map(([k, l]) => (
            <Autocomplete key={k} multiple size="small" options={opts(k)} value={filtros[k] ?? []} getOptionLabel={(v) => nombreOpc(k, v)}
              onChange={(_, v) => setFiltros((f) => ({ ...f, [k]: v }))} renderInput={(p) => <TextField {...p} label={l} />} />
          ))}
          <Typography color="text.secondary" sx={{ fontSize: 12.5 }}>Se esperarán los funcionarios disponibles. Los que tengan una novedad que los excluye aparecen aparte (no se esperan), y si llegan igual se pueden marcar. También podrá agregar a cualquier otra persona durante la formación.</Typography>
        </DialogContent>
        <DialogActions sx={{ p: 2 }}><Button onClick={() => setOpen(false)}>Cancelar</Button><Button variant="contained" disabled={busy || !nombre.trim()} onClick={crear}>Crear y abrir</Button></DialogActions>
      </Dialog>
    </Box>
  )
}
