import { useCallback, useEffect, useMemo, useState } from 'react'
import { Alert, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, MenuItem, Paper, Select, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Tooltip, Typography } from '@mui/material'
import CheckCircleIcon from '@mui/icons-material/CheckCircleOutline'
import WarningAmberIcon from '@mui/icons-material/WarningAmberRounded'
import ErrorOutlineIcon from '@mui/icons-material/ErrorOutline'
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined'
import RestoreIcon from '@mui/icons-material/RestoreOutlined'
import { api, errMsg } from '../api'
import { useAuth } from '../auth'
import type { Parte } from '../types'
import ParteDisplay from '../components/ParteDisplay'
import { ErrorBox, Panel } from '../components/ui'
import { C } from '../theme'

interface Fila { clave: string; texto: string; personas: number; vigentes: number; tipo: string; efecto: string; origen: 'personalizada' | 'regla' | 'defecto'; patron: string | null }
interface Cat { novedades: Fila[]; efectos: { id: string; nombre: string }[]; tipos: { id: string; nombre: string }[] }
interface Check { id: string; ok: boolean; nivel: 'ok' | 'aviso' | 'error' | 'info'; titulo: string; detalle: string }
interface Sim { antes: { disponible: Parte; novedades: Parte }; despues: { disponible: Parte; novedades: Parte }; total_afectados: number; afectados: { id: string; nombre: string; grado: string; novedad: string; antes: { disponible: boolean; con_novedad: boolean }; despues: { disponible: boolean; con_novedad: boolean } }[] }
type Edit = { efecto: string; tipo: string; restaurar?: boolean }

const EFECTO_COLOR: Record<string, string> = { excluye: C.red, no_excluye: C.blue, ignora: C.slate }
const ORIGEN: Record<string, string> = { personalizada: 'Ajuste propio', regla: 'Regla general', defecto: 'Sin regla' }

export default function Reglas() {
  const { fecha } = useAuth()
  const [cat, setCat] = useState<Cat | null>(null)
  const [chk, setChk] = useState<Check[]>([])
  const [edits, setEdits] = useState<Record<string, Edit>>({})
  const [nuevas, setNuevas] = useState<Fila[]>([])
  const [sim, setSim] = useState<Sim | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(''); const [ok, setOk] = useState('')
  const [nt, setNt] = useState(''); const [ne, setNe] = useState('excluye')

  const cargar = useCallback(() => {
    api.get('/reglas/novedades', { params: { fecha } }).then((r) => setCat(r.data)).catch((e) => setErr(errMsg(e)))
    api.get('/reglas/verificacion', { params: { fecha } }).then((r) => setChk(r.data)).catch(() => {})
  }, [fecha])
  useEffect(cargar, [cargar])

  const filas = useMemo(() => [...nuevas, ...(cat?.novedades ?? [])], [cat, nuevas])
  const actual = (f: Fila): Edit => edits[f.clave] ?? { efecto: f.efecto, tipo: f.tipo }
  const cambios = useMemo(() => filas.filter((f) => edits[f.clave]).map((f) => ({ texto: f.texto, ...edits[f.clave] })), [edits, filas])

  const set = (f: Fila, patch: Partial<Edit>) => setEdits((e) => {
    const nuevo = { ...actual(f), ...patch, restaurar: false }
    const n = { ...e }
    if (nuevo.efecto === f.efecto && nuevo.tipo === f.tipo && !nuevas.includes(f)) delete n[f.clave]; else n[f.clave] = nuevo
    return n
  })
  const body = () => ({ cambios: cambios.map((c) => ({ texto: c.texto, efecto: c.restaurar ? undefined : c.efecto, tipo: c.restaurar ? undefined : c.tipo, restaurar: !!c.restaurar })) })

  const simular = async () => {
    setBusy(true); setErr('')
    try { setSim((await api.post('/reglas/novedades/simular', body(), { params: { fecha } })).data) } catch (e) { setErr(errMsg(e)) } finally { setBusy(false) }
  }
  const aplicar = async () => {
    setBusy(true); setErr('')
    try {
      await api.put('/reglas/novedades', body())
      setOk(`Reglas guardadas. Los partes y el panel ya usan la nueva clasificación.`)
      setSim(null); setEdits({}); setNuevas([]); cargar()
    } catch (e) { setErr(errMsg(e)) } finally { setBusy(false) }
  }
  const restaurar = (f: Fila) => setEdits((e) => ({ ...e, [f.clave]: { efecto: f.efecto, tipo: f.tipo, restaurar: true } }))
  const agregar = () => {
    const t = nt.trim(); if (!t) return
    const clave = t.toUpperCase()
    const f: Fila = { clave, texto: t, personas: 0, vigentes: 0, tipo: 'ADMINISTRATIVA', efecto: ne, origen: 'personalizada', patron: null }
    setNuevas((n) => [f, ...n]); setEdits((e) => ({ ...e, [clave]: { efecto: ne, tipo: 'ADMINISTRATIVA' } })); setNt('')
  }

  if (!cat) return <Box sx={{ display: 'grid', placeItems: 'center', height: 300 }}><CircularProgress /></Box>
  const icono = (n: Check['nivel']) => n === 'ok' ? <CheckCircleIcon sx={{ color: C.green }} /> : n === 'error' ? <ErrorOutlineIcon color="error" /> : n === 'info' ? <InfoOutlinedIcon sx={{ color: C.blue }} /> : <WarningAmberIcon sx={{ color: C.amber }} />

  return (
    <Box sx={{ display: 'grid', gap: 2.5, gridTemplateColumns: 'minmax(0, 1fr)' }}>
      <ErrorBox msg={err} />
      {ok && <Alert severity="success" onClose={() => setOk('')}>{ok}</Alert>}

      <Alert severity="info" variant="outlined" icon={false} sx={{ '& b': { whiteSpace: 'nowrap' } }}>
        <b>¿Cómo decide el sistema?</b> Cada texto de la columna NOVEDAD tiene uno de tres efectos:
        <Box component="ul" sx={{ m: 0.5, pl: 2.5 }}>
          <li><b style={{ color: EFECTO_COLOR.excluye }}>Excluye de la fuerza disponible</b>: cuenta como novedad y la persona NO está disponible (vacaciones, incapacidad…).</li>
          <li><b style={{ color: EFECTO_COLOR.no_excluye }}>Novedad, pero sigue disponible</b>: aparece en el parte de novedades, pero la persona SÍ cuenta como disponible (trabajo en casa…).</li>
          <li><b style={{ color: EFECTO_COLOR.ignora }}>No cuenta como novedad</b>: el sistema la trata como si no existiera para los partes.</li>
        </Box>
        Cambie el efecto, pulse <b>Simular impacto</b> para ver cómo quedarían los partes y a quién afecta, y solo entonces <b>Aplicar</b>. No se modifica el Excel.
      </Alert>

      <Panel title="Verificación del parte">
        <Box sx={{ display: 'grid', gap: 0.9 }}>
          {chk.map((c) => (
            <Box key={c.id} sx={{ display: 'flex', gap: 1.2, alignItems: 'flex-start' }}>
              {icono(c.nivel)}
              <Box><Typography sx={{ fontWeight: 600, fontSize: 14 }}>{c.titulo}</Typography><Typography color="text.secondary" sx={{ fontSize: 13 }}>{c.detalle}</Typography></Box>
            </Box>
          ))}
        </Box>
      </Panel>

      <Panel title="Novedades del Excel y su efecto"
        action={cambios.length > 0 && <><Button size="small" onClick={() => { setEdits({}); setNuevas([]) }}>Descartar</Button><Button size="small" variant="contained" disabled={busy} onClick={simular}>Simular impacto ({cambios.length})</Button></>}>
        <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', mb: 1.5 }}>
          <TextField size="small" label="Agregar una novedad que aún no está en el Excel" value={nt} onChange={(e) => setNt(e.target.value)} sx={{ minWidth: 320 }} />
          <Select size="small" value={ne} onChange={(e) => setNe(e.target.value)} sx={{ minWidth: 250 }}>
            {cat.efectos.map((x) => <MenuItem key={x.id} value={x.id}>{x.nombre}</MenuItem>)}
          </Select>
          <Button onClick={agregar} disabled={!nt.trim()}>Agregar</Button>
        </Box>
        <TableContainer sx={{ maxHeight: '60vh' }}>
          <Table size="small" stickyHeader>
            <TableHead><TableRow><TableCell>Novedad (texto del Excel)</TableCell><TableCell align="right">Personas</TableCell><TableCell>Origen</TableCell><TableCell>Efecto</TableCell><TableCell>Tipo</TableCell><TableCell /></TableRow></TableHead>
            <TableBody>
              {filas.map((f) => {
                const a = actual(f); const cambiado = !!edits[f.clave]
                return (
                  <TableRow key={f.clave} hover sx={cambiado ? { bgcolor: 'action.selected' } : undefined}>
                    <TableCell sx={{ fontWeight: 600 }}>{f.texto}</TableCell>
                    <TableCell align="right">{f.personas}{f.personas ? <Typography component="span" sx={{ fontSize: 11, color: 'text.secondary' }}> ({f.vigentes} vig.)</Typography> : null}</TableCell>
                    <TableCell><Tooltip title={f.patron ? `Coincide con la regla: ${f.patron}` : f.origen === 'defecto' ? 'Ninguna regla la reconoce: se excluye por prudencia' : 'Ajuste hecho desde esta pantalla'}>
                      <Chip size="small" label={ORIGEN[f.origen]} color={f.origen === 'defecto' ? 'warning' : 'default'} variant={f.origen === 'personalizada' ? 'filled' : 'outlined'} /></Tooltip></TableCell>
                    <TableCell>
                      <Select size="small" value={a.efecto} onChange={(e) => set(f, { efecto: e.target.value })} sx={{ minWidth: 250, color: EFECTO_COLOR[a.efecto], fontWeight: 600 }}>
                        {cat.efectos.map((x) => <MenuItem key={x.id} value={x.id} sx={{ color: EFECTO_COLOR[x.id], fontWeight: 600 }}>{x.nombre}</MenuItem>)}
                      </Select>
                    </TableCell>
                    <TableCell>
                      <Select size="small" value={a.tipo} onChange={(e) => set(f, { tipo: e.target.value })} sx={{ minWidth: 150 }}>
                        {cat.tipos.map((x) => <MenuItem key={x.id} value={x.id}>{x.nombre}</MenuItem>)}
                      </Select>
                    </TableCell>
                    <TableCell>{f.origen === 'personalizada' && !edits[f.clave]?.restaurar && <Tooltip title="Volver a la regla general"><IconButton size="small" onClick={() => restaurar(f)}><RestoreIcon fontSize="small" /></IconButton></Tooltip>}
                      {edits[f.clave]?.restaurar && <Chip size="small" label="se restaurará" />}</TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </TableContainer>
      </Panel>

      <Dialog open={!!sim} onClose={() => setSim(null)} fullWidth maxWidth="md">
        <DialogTitle>Impacto de los cambios (no se ha guardado nada)</DialogTitle>
        <DialogContent>
          {sim && <>
            <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { md: '1fr 1fr' }, mb: 2 }}>
              {([['Fuerza disponible', sim.antes.disponible, sim.despues.disponible], ['Parte de novedades', sim.antes.novedades, sim.despues.novedades]] as [string, Parte, Parte][]).map(([t, a, d]) => (
                <Paper key={t} variant="outlined" sx={{ p: 1.5 }}>
                  <Typography sx={{ fontWeight: 700, fontSize: 13, mb: 1 }}>{t}</Typography>
                  <Typography sx={{ fontSize: 12, color: 'text.secondary' }}>Antes · {a.total}</Typography><ParteDisplay parte={a} size="md" />
                  <Typography sx={{ fontSize: 12, color: 'text.secondary', mt: 1 }}>Después · <b>{d.total}</b></Typography><ParteDisplay parte={d} size="md" />
                </Paper>
              ))}
            </Box>
            <Typography sx={{ fontWeight: 700, mb: 0.5 }}>{sim.total_afectados} funcionario(s) cambian de estado</Typography>
            {sim.total_afectados === 0 && <Typography color="text.secondary" sx={{ fontSize: 13 }}>Ninguna persona cambia hoy (la regla quedará lista para cuando aparezca esa novedad).</Typography>}
            {sim.afectados.map((x) => (
              <Typography key={x.id} sx={{ fontSize: 13 }}>
                <b>{x.grado}</b> {x.nombre} · {x.novedad}: {x.antes.disponible ? 'disponible' : 'no disponible'} → <b>{x.despues.disponible ? 'disponible' : 'no disponible'}</b>
                {x.antes.con_novedad !== x.despues.con_novedad && (x.despues.con_novedad ? ' · pasa a contar como novedad' : ' · deja de contar como novedad')}
              </Typography>
            ))}
          </>}
        </DialogContent>
        <DialogActions sx={{ p: 2 }}><Button onClick={() => setSim(null)}>Seguir editando</Button><Button variant="contained" color="secondary" disabled={busy} onClick={aplicar}>Aplicar cambios</Button></DialogActions>
      </Dialog>
    </Box>
  )
}
