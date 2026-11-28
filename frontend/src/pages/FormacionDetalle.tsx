import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Alert, Dialog, DialogActions, DialogContent, DialogTitle, Box, Button, Chip, IconButton, InputAdornment, Tooltip, LinearProgress, Paper, Tab, Tabs, TextField, Typography } from '@mui/material'
import ArrowBackIcon from '@mui/icons-material/ArrowBack'
import SearchIcon from '@mui/icons-material/Search'
import DownloadIcon from '@mui/icons-material/FileDownloadOutlined'
import CheckCircleIcon from '@mui/icons-material/CheckCircle'
import RadioButtonUncheckedIcon from '@mui/icons-material/RadioButtonUnchecked'
import { api, download, errMsg } from '../api'
import { useAuth } from '../auth'
import type { Funcionario, Parte } from '../types'
import ParteDisplay from '../components/ParteDisplay'
import NovedadDialog from '../components/NovedadDialog'
import AgregarPersonaDialog from '../components/AgregarPersonaDialog'
import PersonAddIcon from '@mui/icons-material/PersonAddAlt1Outlined'
import EventNoteIcon from '@mui/icons-material/EventNoteOutlined'
import { ErrorBox } from '../components/ui'
import { C } from '../theme'

interface Persona { funcionario_id: string; nombre: string; grado: string; grupo: string | null; turno: string | null; novedad: string | null; tipo_novedad: string | null; categoria: string | null; origen: 'esperado' | 'con_novedad' | 'adicional' | 'aparte'; presente: boolean; hora: string | null; marcado_por: string | null }
interface TipoParte { tipo: string; nombre: string; color: string | null; aparte: boolean; total: number; presentes: number; parte: Parte }
interface Det {
  congelada: boolean
  formacion: { id: number; nombre: string; fecha: string; hora?: string; estado: string; descripcion: string | null; filtros: Record<string, string[]> }
  resumen: { esperados: number; presentes_esperados: number; faltan: number; con_novedad: number; presentes_con_novedad: number; aparte: number; presentes_aparte: number; adicionales: number; presentes_total: number }
  partes: { esperado: Parte; presente: Parte; falta: Parte; adicionales: Parte }
  novedades_por_tipo: TipoParte[]; partes_aparte: TipoParte[]; personas: Persona[]
}
const hora = (s: string | null) => (s ? new Date(s).toLocaleTimeString('es-CO', { hour: '2-digit', minute: '2-digit' }) : '')

export default function FormacionDetalle() {
  const { id } = useParams()
  const nav = useNavigate()
  const { can } = useAuth()
  const puede = can('formacion')
  const [d, setD] = useState<Det | null>(null)
  const [tab, setTab] = useState('faltan'); const [q, setQ] = useState('')
  const [err, setErr] = useState('')
  const [agregar, setAgregar] = useState(false)
  const [borrar, setBorrar] = useState(false)
  const [repro, setRepro] = useState(false); const [rf, setRf] = useState(''); const [rh, setRh] = useState('')
  const [tipoSel, setTipoSel] = useState('')       // al pulsar un parte por tipo, se listan quiénes lo componen
  const ocupado = useRef(false)
  const [nov, setNov] = useState<Funcionario | null>(null)
  const [usados, setUsados] = useState<string[]>([])
  useEffect(() => { api.get('/novedades-catalogo').then((r) => setUsados(r.data.usados)).catch(() => {}) }, [])
  const abrirNovedad = async (p: Persona) => {
    try { setNov((await api.get(`/personal/${encodeURIComponent(p.funcionario_id)}`, { params: { fecha: d?.formacion.fecha } })).data) } catch (e) { setErr(errMsg(e)) }
  }

  const cargar = useCallback(() => {
    if (ocupado.current) return
    api.get(`/formaciones/${id}`).then((r) => { if (!ocupado.current) { setD(r.data); setErr('') } }).catch((e) => setErr(errMsg(e)))
  }, [id])
  useEffect(() => { cargar(); const t = setInterval(cargar, 5000); return () => clearInterval(t) }, [cargar])   // "en vivo": varias personas pueden marcar a la vez

  const accion = async (fn: () => Promise<{ data: Det }>, optimista?: (x: Det) => Det) => {
    ocupado.current = true
    if (optimista) setD((x) => (x ? optimista(x) : x))
    try { setD((await fn()).data); setErr('') } catch (e) { setErr(errMsg(e)) } finally { ocupado.current = false; cargar() }
  }
  const marcar = (p: Persona) => accion(() => api.post(`/formaciones/${id}/marcar`, { funcionario_id: p.funcionario_id, presente: !p.presente }),
    (x) => ({ ...x, personas: x.personas.map((y) => (y.funcionario_id === p.funcionario_id ? { ...y, presente: !y.presente, hora: !y.presente ? new Date().toISOString() : null } : y)) }))

  const lista = useMemo(() => {
    if (!d) return []
    const t = q.trim().toUpperCase()
    return d.personas.filter((p) => {
      const okTab = tipoSel ? p.tipo_novedad === tipoSel
        : tab === 'faltan' ? p.origen === 'esperado' && !p.presente : tab === 'presentes' ? p.presente
        : tab === 'novedad' ? p.origen === 'con_novedad' && !p.presente : tab === 'aparte' ? p.origen === 'aparte'
        : tab === 'adicionales' ? p.origen === 'adicional' : true
      return okTab && (!t || p.nombre?.toUpperCase().includes(t) || p.funcionario_id.includes(t) || p.grado?.toUpperCase() === t)
    })
  }, [d, tab, q, tipoSel])

  if (!d) return <ErrorBox msg={err || ''} />
  const { formacion: f, resumen: r } = d
  const abierta = f.estado === 'abierta'
  const pct = r.esperados ? (100 * r.presentes_esperados) / r.esperados : 100
  const filtroTxt = Object.entries(f.filtros).map(([k, v]) => `${k}: ${v.join(', ')}`).join(' · ') || 'toda la oficina'

  return (
    <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: 'minmax(0, 1fr)' }}>
      <ErrorBox msg={err} />
      {d.congelada
        ? <Alert severity="info" variant="outlined">Formación cerrada: el resultado quedó fijo y ya no cambia con el personal. Reábrala para volver a calcularla con los datos actuales.</Alert>
        : <Alert severity="success" variant="outlined" sx={{ py: 0 }}>En vivo: la lista se recalcula sola con el personal y las novedades vigentes el {f.fecha.split('-').reverse().join('/')} a las {f.hora ?? '00:00'}. Quien reciba una novedad que lo excluye pasa a «Con novedad»; las marcas de llegada se conservan.</Alert>}
      <Box sx={{ display: 'flex', gap: 1.5, alignItems: 'center', flexWrap: 'wrap' }}>
        <Button startIcon={<ArrowBackIcon />} onClick={() => nav('/formaciones')}>Formaciones</Button>
        <Box sx={{ flex: 1, minWidth: 200 }}>
          <Typography variant="h6">{f.nombre} <Chip size="small" sx={{ ml: 1 }} label={abierta ? 'En curso' : 'Cerrada'} color={abierta ? 'success' : 'default'} /></Typography>
          <Typography color="text.secondary" sx={{ fontSize: 13 }}>{f.fecha.split('-').reverse().join('/')} {f.hora ?? ''} · {filtroTxt}{f.descripcion ? ` · ${f.descripcion}` : ''}</Typography>
        </Box>
        {puede && abierta && <Button variant="outlined" onClick={() => { setRf(f.fecha); setRh(f.hora ?? '08:00'); setRepro(true) }}>Cambiar fecha y hora</Button>}
        {puede && <Button color="error" onClick={() => setBorrar(true)}>Eliminar</Button>}
        {can('exportar') && <Button startIcon={<DownloadIcon />} variant="outlined" onClick={() => download(`/export/formacion/${id}`, {}, `formacion_${id}.xlsx`).catch((e) => setErr(errMsg(e)))}>Exportar</Button>}
        {puede && (abierta
          ? <Button variant="contained" color="warning" onClick={() => accion(() => api.post(`/formaciones/${id}/cerrar`))}>Cerrar formación</Button>
          : <Button variant="outlined" onClick={() => accion(() => api.post(`/formaciones/${id}/reabrir`))}>Reabrir</Button>)}
      </Box>

      {/* Partes en vivo */}
      <Paper sx={{ p: { xs: 2, md: 3 }, color: '#fff', background: `linear-gradient(150deg, ${C.navy}, ${C.navy2})` }}>
        <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 2, flexWrap: 'wrap', mb: 1 }}>
          <Typography sx={{ fontSize: { xs: 40, md: 56 }, fontWeight: 800, lineHeight: 1, color: r.faltan ? '#ff9b8f' : '#6fe0b5' }}>{r.faltan}</Typography>
          <Typography sx={{ fontSize: 18, opacity: 0.9 }}>{r.faltan === 1 ? 'falta por llegar' : 'faltan por llegar'}</Typography>
          <Box sx={{ flex: 1 }} />
          <Typography sx={{ opacity: 0.8 }}>{r.presentes_esperados} de {r.esperados} esperados ya están · {r.presentes_total} presentes en total</Typography>
        </Box>
        <LinearProgress variant="determinate" value={pct} sx={{ height: 10, borderRadius: 5, bgcolor: 'rgba(255,255,255,.18)', '& .MuiLinearProgress-bar': { bgcolor: pct === 100 ? '#4cc29a' : '#d9b43a', borderRadius: 5 } }} />
        <Box sx={{ display: 'grid', gap: 3, gridTemplateColumns: { xs: '1fr', md: 'repeat(2, auto)', xl: 'repeat(4, auto)' }, justifyContent: 'start', mt: 2.5 }}>
          {([['PARTE ESPERADO', d.partes.esperado], ['PARTE PRESENTE', d.partes.presente], ['PARTE QUE FALTA', d.partes.falta], ['LLEGARON SIN ESTAR PREVISTOS', d.partes.adicionales]] as [string, Parte][]).map(([t, x]) => (
            <Box key={t}><Typography sx={{ fontSize: 11.5, letterSpacing: 1.5, opacity: 0.7, fontWeight: 600, mb: 0.6 }}>{t} · {x.total}</Typography><ParteDisplay onDark parte={x} size="md" /></Box>
          ))}
        </Box>
      </Paper>

      {/* Búsqueda rápida + adicionar */}
      <Box sx={{ display: 'flex', gap: 1.5, flexWrap: 'wrap' }}>
        <TextField size="small" placeholder="Buscar por nombre, cédula o grado (TC, MY, SI…)" value={q} onChange={(e) => setQ(e.target.value)} sx={{ flex: 1, minWidth: 260, bgcolor: 'background.paper' }}
          InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> }} />
        {puede && abierta && <Button variant="contained" color="secondary" startIcon={<PersonAddIcon />} onClick={() => setAgregar(true)}>Agregar a quien llegó sin estar previsto</Button>}
      </Box>

      {/* Parte de cada tipo de novedad: al pulsar, se muestra quiénes son */}
      {(d.novedades_por_tipo.length > 0 || d.partes_aparte.length > 0) && (
        <Box>
          <Typography sx={{ fontWeight: 700, color: 'primary.main', mb: 1 }}>Novedades por tipo <Typography component="span" color="text.secondary" sx={{ fontSize: 12.5 }}>· pulse un parte para ver quiénes lo componen</Typography></Typography>
          <Box sx={{ display: 'grid', gap: 1.2, gridTemplateColumns: { xs: '1fr', md: 'repeat(2, 1fr)', xl: 'repeat(3, 1fr)' } }}>
            {[...d.partes_aparte, ...d.novedades_por_tipo].map((t) => (
              <Paper key={t.tipo} variant="outlined" onClick={() => setTipoSel(tipoSel === t.tipo ? '' : t.tipo)}
                sx={{ p: 1.4, cursor: 'pointer', borderColor: tipoSel === t.tipo ? 'primary.main' : 'divider', borderWidth: tipoSel === t.tipo ? 2 : 1,
                  borderLeft: `5px solid ${t.color ?? '#7a8794'}`, '&:hover': { boxShadow: 2 } }}>
                <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 0.6 }}>
                  <Typography sx={{ fontWeight: 700, fontSize: 14, flex: 1 }}>{t.nombre}</Typography>
                  {t.aparte && <Chip size="small" color="secondary" label="Parte aparte" />}
                  <Chip size="small" variant="outlined" label={`${t.total} · ${t.presentes} presentes`} />
                </Box>
                <ParteDisplay parte={t.parte} size="md" />
              </Paper>
            ))}
          </Box>
        </Box>
      )}
      {tipoSel && <Alert severity="info" variant="outlined" action={<Button size="small" onClick={() => setTipoSel('')}>Quitar filtro</Button>} sx={{ py: 0 }}>Mostrando solo los funcionarios con novedad «{[...d.partes_aparte, ...d.novedades_por_tipo].find((t) => t.tipo === tipoSel)?.nombre}».</Alert>}

      <Tabs value={tipoSel ? false : tab} onChange={(_, v) => { setTab(v); setTipoSel('') }} variant="scrollable" scrollButtons="auto">
        <Tab value="faltan" label={`Faltan (${r.faltan})`} />
        <Tab value="presentes" label={`Presentes (${r.presentes_total})`} />
        <Tab value="novedad" label={`Con novedad (${r.con_novedad - r.presentes_con_novedad})`} />
        {r.aparte > 0 && <Tab value="aparte" label={`Parte aparte (${r.aparte})`} />}
        <Tab value="adicionales" label={`Sin estar previstos (${r.adicionales})`} />
        <Tab value="todos" label={`Todos (${d.personas.length})`} />
      </Tabs>

      {/* Lista: un toque marca/desmarca */}
      <Box sx={{ display: 'grid', gap: 0.8 }}>
        {lista.map((p) => (
          <Paper key={p.funcionario_id} variant="outlined" onClick={puede && abierta ? () => marcar(p) : undefined}
            sx={{ p: 1.4, display: 'flex', alignItems: 'center', gap: 1.5, cursor: puede && abierta ? 'pointer' : 'default', borderColor: p.presente ? C.green : 'divider',
              bgcolor: p.presente ? (t) => (t.palette.mode === 'dark' ? 'rgba(42,140,106,.16)' : '#eaf6f0') : 'background.paper', '&:hover': puede && abierta ? { boxShadow: 2 } : {} }}>
            {p.presente ? <CheckCircleIcon sx={{ color: C.green, fontSize: 30 }} /> : <RadioButtonUncheckedIcon sx={{ color: 'text.disabled', fontSize: 30 }} />}
            <Typography sx={{ fontWeight: 800, width: 52 }}>{p.grado}</Typography>
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Typography sx={{ fontWeight: 600 }} noWrap>{p.nombre}</Typography>
              <Typography color="text.secondary" sx={{ fontSize: 12.5 }}>{p.grupo ?? 'sin grupo'} · turno {p.turno ?? '—'}</Typography>
            </Box>
            {p.novedad && <Chip size="small" color={p.origen === 'con_novedad' ? 'error' : 'warning'} variant="outlined" label={p.novedad} />}
            {p.origen === 'adicional' && <Chip size="small" color="info" variant="outlined" label="Sin estar previsto" />}
            {p.origen === 'aparte' && <Chip size="small" color="secondary" variant="outlined" label="Parte aparte" />}
            {p.presente && <Typography sx={{ fontSize: 12, color: 'text.secondary', minWidth: 90, textAlign: 'right' }}>{hora(p.hora)} · {p.marcado_por}</Typography>}
            {can('novedades') && abierta && <Tooltip title="Registrar novedad a este funcionario"><IconButton size="small" onClick={(e) => { e.stopPropagation(); abrirNovedad(p) }}><EventNoteIcon fontSize="small" /></IconButton></Tooltip>}
          </Paper>
        ))}
        {!lista.length && <Typography color="text.secondary" sx={{ py: 5, textAlign: 'center' }}>{tab === 'faltan' && !q ? '¡Todos los esperados ya llegaron!' : 'Sin resultados'}</Typography>}
      </Box>
      <Dialog open={borrar} onClose={() => setBorrar(false)} fullWidth maxWidth="xs">
        <DialogTitle>Eliminar formación</DialogTitle>
        <DialogContent><Typography sx={{ fontSize: 14 }}>Se eliminará «<b>{f.nombre}</b>» con todas sus marcas de llegada ({r.presentes_total} presentes). No se puede deshacer. Si solo terminó, use <b>Cerrar formación</b>: queda guardada y se puede exportar.</Typography></DialogContent>
        <DialogActions sx={{ p: 2 }}><Button onClick={() => setBorrar(false)}>Cancelar</Button>
          <Button variant="contained" color="error" onClick={async () => { try { await api.delete(`/formaciones/${id}`); nav('/formaciones') } catch (e) { setErr(errMsg(e)); setBorrar(false) } }}>Eliminar</Button></DialogActions>
      </Dialog>
      <Dialog open={repro} onClose={() => setRepro(false)} fullWidth maxWidth="xs">
        <DialogTitle>Cambiar fecha y hora de la formación</DialogTitle>
        <DialogContent sx={{ display: 'grid', gap: 2, pt: '10px !important' }}>
          <Typography color="text.secondary" sx={{ fontSize: 13 }}>La lista de quién debe llegar se recalcula con las novedades vigentes en ese momento. Las marcas de llegada se conservan.</Typography>
          <TextField label="Fecha" type="date" value={rf} onChange={(e) => setRf(e.target.value)} InputLabelProps={{ shrink: true }} />
          <TextField label="Hora" type="time" value={rh} onChange={(e) => setRh(e.target.value)} InputLabelProps={{ shrink: true }} />
        </DialogContent>
        <DialogActions sx={{ p: 2 }}><Button onClick={() => setRepro(false)}>Cancelar</Button>
          <Button variant="contained" disabled={!rf || !rh} onClick={() => { setRepro(false); accion(() => api.post(`/formaciones/${id}/instante`, { fecha: rf, hora: rh })) }}>Guardar</Button></DialogActions>
      </Dialog>
      <AgregarPersonaDialog open={agregar} onClose={() => setAgregar(false)} fechaFormacion={f.fecha} horaFormacion={f.hora} yaEnLista={new Set(d.personas.map((p) => p.funcionario_id))}
        onPick={(x) => accion(() => api.post(`/formaciones/${id}/adicionar`, { funcionario_id: x.id }))} />
      <NovedadDialog open={!!nov} funcionario={nov} usados={usados} inicioDefault={f.hora ? `${f.fecha}T${f.hora}` : f.fecha} onClose={() => setNov(null)} onSaved={() => { setNov(null); cargar() }} />
    </Box>
  )
}
