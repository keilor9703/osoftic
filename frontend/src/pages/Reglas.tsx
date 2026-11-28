import { useCallback, useEffect, useMemo, useState } from 'react'
import { Alert, Switch, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, MenuItem, Paper, Select, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Tooltip, Typography } from '@mui/material'
import CheckCircleIcon from '@mui/icons-material/CheckCircleOutline'
import WarningAmberIcon from '@mui/icons-material/WarningAmberRounded'
import ErrorOutlineIcon from '@mui/icons-material/ErrorOutline'
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined'
import RestoreIcon from '@mui/icons-material/RestoreOutlined'
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline'
import AddIcon from '@mui/icons-material/Add'
import { api, errMsg } from '../api'
import { useAuth } from '../auth'
import { useMovil } from '../responsive'
import type { Parte } from '../types'
import ParteDisplay from '../components/ParteDisplay'
import { ErrorBox, Panel } from '../components/ui'
import { C } from '../theme'

interface Fila { clave: string; texto: string; personas: number; vigentes: number; tipo: string; efecto: string; origen: 'personalizada' | 'regla' | 'defecto'; patron: string | null }
interface TipoCfg { id: string; nombre: string; color: string | null; personas: number; efecto: string | null; aparte: boolean; textos: number; propio: boolean; eliminable: boolean }
interface Cat { tipos_eliminados: { id: string; nombre: string }[]; por_tipo: TipoCfg[]; novedades: Fila[]; efectos: { id: string; nombre: string }[]; tipos: { id: string; nombre: string }[] }
interface Check { id: string; ok: boolean; nivel: 'ok' | 'aviso' | 'error' | 'info'; titulo: string; detalle: string }
interface Sim { antes: { disponible: Parte; novedades: Parte }; despues: { disponible: Parte; novedades: Parte }; total_afectados: number; afectados: { id: string; nombre: string; grado: string; novedad: string; antes: { disponible: boolean; con_novedad: boolean }; despues: { disponible: boolean; con_novedad: boolean } }[] }
type Edit = { efecto: string; tipo: string; restaurar?: boolean }

const EFECTO_COLOR: Record<string, string> = { excluye: C.red, no_excluye: C.blue, ignora: C.slate }
const ORIGEN: Record<string, string> = { personalizada: 'Ajuste propio', regla: 'Regla general', defecto: 'Sin regla' }

export default function Reglas() {
  const { fecha } = useAuth()
  const movil = useMovil()
  const [cat, setCat] = useState<Cat | null>(null)
  const [chk, setChk] = useState<Check[]>([])
  const [edits, setEdits] = useState<Record<string, Edit>>({})
  const [nuevas, setNuevas] = useState<Fila[]>([])
  const [sim, setSim] = useState<Sim | null>(null)
  const [tipoEdits, setTipoEdits] = useState<Record<string, { efecto?: string; aparte?: boolean }>>({})
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(''); const [ok, setOk] = useState('')
  const [nt, setNt] = useState(''); const [ne, setNe] = useState('excluye'); const [ntipo, setNtipo] = useState('ADMINISTRATIVA')
  const [tn, setTn] = useState(''); const [tc, setTc] = useState('#6b5ca5'); const [tdel, setTdel] = useState<TipoCfg | null>(null)
  // crear / eliminar / reponer tipos: se guardan al instante (no cambian a nadie hasta que se usen)
  const tipoAccion = async (t: Record<string, unknown>, msg: string) => {
    setBusy(true); setErr('')
    try { await api.put('/reglas/novedades', { tipos: [t] }); setOk(msg); cargar() } catch (e) { setErr(errMsg(e)) } finally { setBusy(false); setTdel(null) }
  }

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
  const setTipo = (t: TipoCfg, patch: { efecto?: string; aparte?: boolean }) => setTipoEdits((e) => {
    const n = { ...(e[t.id] ?? {}), ...patch }
    if (n.efecto !== undefined && n.efecto === (t.efecto ?? 'segun_texto')) delete n.efecto
    if (n.aparte !== undefined && n.aparte === t.aparte) delete n.aparte
    const r = { ...e }
    if (Object.keys(n).length) r[t.id] = n; else delete r[t.id]
    return r
  })
  const nTipos = Object.keys(tipoEdits).length
  const body = () => ({ tipos: Object.entries(tipoEdits).map(([tipo, v]) => ({ tipo, ...v })), cambios: cambios.map((c) => ({ texto: c.texto, efecto: c.restaurar ? undefined : c.efecto, tipo: c.restaurar ? undefined : c.tipo, restaurar: !!c.restaurar })) })

  const simular = async () => {
    setBusy(true); setErr('')
    try { setSim((await api.post('/reglas/novedades/simular', body(), { params: { fecha } })).data) } catch (e) { setErr(errMsg(e)) } finally { setBusy(false) }
  }
  const aplicar = async () => {
    setBusy(true); setErr('')
    try {
      await api.put('/reglas/novedades', body())
      setOk(`Reglas guardadas. Los partes y el panel ya usan la nueva clasificación.`)
      setSim(null); setEdits({}); setNuevas([]); setTipoEdits({}); cargar()
    } catch (e) { setErr(errMsg(e)) } finally { setBusy(false) }
  }
  const restaurar = (f: Fila) => setEdits((e) => ({ ...e, [f.clave]: { efecto: f.efecto, tipo: f.tipo, restaurar: true } }))
  const agregar = () => {
    const t = nt.trim(); if (!t) return
    const clave = t.toUpperCase()
    const f: Fila = { clave, texto: t, personas: 0, vigentes: 0, tipo: ntipo, efecto: ne, origen: 'personalizada', patron: null }
    setNuevas((n) => [f, ...n]); setEdits((e) => ({ ...e, [clave]: { efecto: ne, tipo: ntipo } })); setNt('')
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

      <Panel title="Por tipo de novedad: qué efecto tiene y si va en un parte aparte"
        action={cambios.length + nTipos > 0 && <Button size="small" variant="contained" disabled={busy} onClick={simular}>Simular impacto ({cambios.length + nTipos})</Button>}>
        <Typography color="text.secondary" sx={{ fontSize: 13, mb: 1.2 }}>
          El efecto de un tipo se aplica a <b>todas</b> las novedades de ese tipo (un ajuste puesto sobre un texto concreto, más abajo, tiene prioridad).
          Con <b>parte aparte</b>, en las formaciones esas personas no se mezclan con las novedades: salen en su propio parte (p. ej. comisión), no se esperan ni cuentan como faltantes.
        </Typography>
        <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', alignItems: 'center', mb: 1.5 }}>
          <TextField size="small" label="Nuevo tipo de novedad" placeholder="Ej.: Estudio, Misión especial" value={tn} onChange={(e) => setTn(e.target.value)} sx={{ minWidth: 280 }} inputProps={{ maxLength: 40 }} />
          <Tooltip title="Color del tipo en gráficos y listas"><Box component="input" type="color" value={tc} onChange={(e: React.ChangeEvent<HTMLInputElement>) => setTc(e.target.value)} sx={{ width: 42, height: 38, border: '1px solid', borderColor: 'divider', borderRadius: 1, p: 0.3, bgcolor: 'background.paper', cursor: 'pointer' }} /></Tooltip>
          <Button variant="outlined" startIcon={<AddIcon />} disabled={!tn.trim() || busy} onClick={() => { tipoAccion({ crear: true, nombre: tn.trim(), color: tc }, `Tipo «${tn.trim()}» creado. Ya puede asignarlo a novedades y configurarlo abajo.`); setTn('') }}>Agregar tipo</Button>
          {cat.tipos_eliminados.length > 0 && <Box sx={{ display: 'flex', gap: 0.8, alignItems: 'center', flexWrap: 'wrap', ml: 'auto' }}>
            <Typography color="text.secondary" sx={{ fontSize: 12.5 }}>Eliminados:</Typography>
            {cat.tipos_eliminados.map((x) => <Chip key={x.id} size="small" label={`${x.nombre} · restaurar`} onClick={() => tipoAccion({ tipo: x.id, reponer: true }, `Tipo «${x.nombre}» restaurado.`)} icon={<RestoreIcon />} />)}
          </Box>}
        </Box>
        <TableContainer>
          <Table size="small">
            <TableHead><TableRow><TableCell>Tipo</TableCell><TableCell align="right">Personas con novedad vigente</TableCell><TableCell>Efecto del tipo</TableCell><TableCell align="center">Parte aparte en formaciones</TableCell><TableCell /></TableRow></TableHead>
            <TableBody>
              {cat.por_tipo.map((t) => {
                const ed = tipoEdits[t.id] ?? {}; const ef = ed.efecto ?? (t.efecto ?? 'segun_texto'); const ap = ed.aparte ?? t.aparte
                return (
                  <TableRow key={t.id} hover sx={Object.keys(ed).length ? { bgcolor: 'action.selected' } : undefined}>
                    <TableCell sx={{ fontWeight: 600 }}><Box component="span" sx={{ display: 'inline-block', width: 10, height: 10, borderRadius: '50%', bgcolor: t.color ?? 'text.disabled', mr: 1 }} />{t.nombre}</TableCell>
                    <TableCell align="right">{t.personas}</TableCell>
                    <TableCell>
                      <Select size="small" value={ef} onChange={(e) => setTipo(t, { efecto: e.target.value })} sx={{ minWidth: 260, color: EFECTO_COLOR[ef] ?? 'text.secondary', fontWeight: 600 }}>
                        <MenuItem value="segun_texto">Según cada novedad</MenuItem>
                        {cat.efectos.map((x) => <MenuItem key={x.id} value={x.id} sx={{ color: EFECTO_COLOR[x.id], fontWeight: 600 }}>{x.nombre}</MenuItem>)}
                      </Select>
                    </TableCell>
                    <TableCell align="center"><Switch checked={ap} onChange={(e) => setTipo(t, { aparte: e.target.checked })} color="secondary" /></TableCell>
                    <TableCell align="right">{t.eliminable && <Tooltip title={t.textos ? `Lo usan ${t.textos} novedad(es): reclasifíquelas para poder eliminarlo` : 'Eliminar este tipo'}><span><IconButton size="small" color="error" disabled={busy} onClick={() => setTdel(t)}><DeleteOutlineIcon fontSize="small" /></IconButton></span></Tooltip>}</TableCell>
                  </TableRow>)
              })}
            </TableBody>
          </Table>
        </TableContainer>
      </Panel>

      <Panel title="Novedades del Excel y su efecto"
        action={cambios.length + nTipos > 0 && <><Button size="small" onClick={() => { setEdits({}); setNuevas([]); setTipoEdits({}) }}>Descartar</Button><Button size="small" variant="contained" disabled={busy} onClick={simular}>Simular impacto ({cambios.length + nTipos})</Button></>}>
        <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', mb: 1.5 }}>
          <TextField size="small" label="Agregar una novedad que aún no está en el Excel" value={nt} onChange={(e) => setNt(e.target.value)} sx={{ minWidth: 320 }} />
          <Select size="small" value={ne} onChange={(e) => setNe(e.target.value)} sx={{ minWidth: 250 }}>
            {cat.efectos.map((x) => <MenuItem key={x.id} value={x.id}>{x.nombre}</MenuItem>)}
          </Select>
          <Select size="small" value={ntipo} onChange={(e) => setNtipo(e.target.value)} sx={{ minWidth: 180 }}>
            {cat.tipos.map((x) => <MenuItem key={x.id} value={x.id}>{x.nombre}</MenuItem>)}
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

      <Dialog open={!!tdel} onClose={() => setTdel(null)} fullWidth maxWidth="xs">
        <DialogTitle>Eliminar el tipo «{tdel?.nombre}»</DialogTitle>
        <DialogContent>
          <Typography sx={{ fontSize: 14 }}>
            {tdel?.textos ? <>Este tipo lo usan <b>{tdel.textos}</b> novedad(es) del Excel: el sistema no permitirá eliminarlo hasta que las reclasifique a otro tipo (en la tabla de abajo).</>
              : <>No hay novedades usando este tipo. {tdel?.propio ? 'Se borrará del todo.' : 'Se ocultará y podrá restaurarlo desde «Eliminados».'}</>}
          </Typography>
        </DialogContent>
        <DialogActions sx={{ p: 2 }}><Button onClick={() => setTdel(null)}>Cancelar</Button><Button variant="contained" color="error" disabled={busy} onClick={() => tdel && tipoAccion({ tipo: tdel.id, eliminar: true }, `Tipo «${tdel.nombre}» eliminado.`)}>Eliminar</Button></DialogActions>
      </Dialog>

      <Dialog open={!!sim} onClose={() => setSim(null)} fullWidth maxWidth="md" fullScreen={movil}>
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
