import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Alert, Dialog, DialogActions, DialogContent, DialogTitle, Box, Button, Chip, IconButton, InputAdornment, Tooltip, LinearProgress, Paper, Tab, Tabs, TextField, Typography } from '@mui/material'
import ArrowBackIcon from '@mui/icons-material/ArrowBack'
import SearchIcon from '@mui/icons-material/Search'
import DownloadIcon from '@mui/icons-material/FileDownloadOutlined'
import CheckCircleIcon from '@mui/icons-material/CheckCircle'
import RadioButtonUncheckedIcon from '@mui/icons-material/RadioButtonUnchecked'
import { api, download, errMsg } from '../api'
import { useMovil } from '../responsive'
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
  const movil = useMovil()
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
  const grandes = Math.max(d.partes.esperado.total, d.partes.presente.total, d.partes.falta.total) >= 60   // cifras de 3 dígitos no caben en 2 columnas
  const pct = r.esperados ? (100 * r.presentes_esperados) / r.esperados : 100
  const filtroTxt = Object.entries(f.filtros).map(([k, v]) => `${k}: ${v.join(', ')}`).join(' · ') || 'toda la oficina'

  return (
    <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: 'minmax(0, 1fr)' }}>
      <ErrorBox msg={err} />
      {d.congelada
        ? <Alert severity="info" variant="outlined" sx={{ py: 0 }}>{movil ? 'Cerrada: el resultado quedó fijo. Reábrala para recalcular.' : 'Formación cerrada: el resultado quedó fijo y ya no cambia con el personal. Reábrala para volver a calcularla con los datos actuales.'}</Alert>
        : <Alert severity="success" variant="outlined" sx={{ py: 0, '& .MuiAlert-message': { fontSize: { xs: 12.5, sm: 14 } } }}>
            {movil ? <>En vivo · evaluada el {f.fecha.split('-').reverse().join('/')} a las {f.hora ?? '00:00'}</> : <>En vivo: la lista se recalcula sola con el personal y las novedades vigentes el {f.fecha.split('-').reverse().join('/')} a las {f.hora ?? '00:00'}. Quien reciba una novedad que lo excluye pasa a «Con novedad»; las marcas de llegada se conservan.</>}
          </Alert>}
      <Box sx={{ display: 'flex', gap: { xs: 1, sm: 1.5 }, alignItems: { sm: 'center' }, flexWrap: 'wrap', flexDirection: { xs: 'column', sm: 'row' } }}>
        <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1, flex: 1, minWidth: 0, width: '100%' }}>
          <IconButton onClick={() => nav('/formaciones')} aria-label="Volver a formaciones" sx={{ mt: { xs: -0.5, sm: 0 } }}><ArrowBackIcon /></IconButton>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
              <Typography variant="h6" sx={{ fontSize: { xs: 18, sm: 20 }, lineHeight: 1.25, overflowWrap: 'anywhere' }}>{f.nombre}</Typography>
              <Chip size="small" label={abierta ? 'En curso' : 'Cerrada'} color={abierta ? 'success' : 'default'} />
            </Box>
            <Typography color="text.secondary" sx={{ fontSize: 13, overflowWrap: 'anywhere' }}>{f.fecha.split('-').reverse().join('/')} {f.hora ?? ''} · {filtroTxt}{f.descripcion ? ` · ${f.descripcion}` : ''}</Typography>
          </Box>
        </Box>
        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr 1fr', sm: 'none' }, gridAutoFlow: { sm: 'column' }, gap: 1, width: { xs: '100%', sm: 'auto' } }}>
          {puede && abierta && <Button variant="outlined" size={movil ? 'small' : 'medium'} onClick={() => { setRf(f.fecha); setRh(f.hora ?? '08:00'); setRepro(true) }}>Fecha y hora</Button>}
          {can('exportar') && <Button startIcon={<DownloadIcon />} size={movil ? 'small' : 'medium'} variant="outlined" onClick={() => download(`/export/formacion/${id}`, {}, `formacion_${id}.xlsx`).catch((e) => setErr(errMsg(e)))}>Exportar</Button>}
          {puede && (abierta
            ? <Button variant="contained" color="warning" onClick={() => accion(() => api.post(`/formaciones/${id}/cerrar`))} sx={{ gridColumn: { xs: '1 / -1', sm: 'auto' } }}>Cerrar formación</Button>
            : <Button variant="outlined" onClick={() => accion(() => api.post(`/formaciones/${id}/reabrir`))} sx={{ gridColumn: { xs: '1 / -1', sm: 'auto' } }}>Reabrir</Button>)}
          {puede && <Button color="error" size={movil ? 'small' : 'medium'} onClick={() => setBorrar(true)} sx={{ gridColumn: { xs: '1 / -1', sm: 'auto' } }}>Eliminar formación</Button>}
        </Box>
      </Box>

      {/* Partes en vivo */}
      <Paper sx={{ p: { xs: 2, md: 3 }, color: '#fff', background: `linear-gradient(150deg, ${C.navy}, ${C.navy2})` }}>
        <Box sx={{ display: 'flex', alignItems: 'baseline', gap: { xs: 1.2, sm: 2 }, flexWrap: 'wrap', mb: 1 }}>
          <Typography sx={{ fontSize: { xs: 40, md: 56 }, fontWeight: 800, lineHeight: 1, color: r.faltan ? '#ff9b8f' : '#6fe0b5' }}>{r.faltan}</Typography>
          <Typography sx={{ fontSize: { xs: 16, sm: 18 }, opacity: 0.9 }}>{r.faltan === 1 ? 'falta por llegar' : 'faltan por llegar'}</Typography>
          <Box sx={{ flex: { sm: 1 } }} />
          <Typography sx={{ opacity: 0.8, fontSize: { xs: 13, sm: 16 }, width: { xs: '100%', sm: 'auto' } }}>{r.presentes_esperados} de {r.esperados} esperados ya están · {r.presentes_total} presentes en total</Typography>
        </Box>
        <LinearProgress variant="determinate" value={pct} sx={{ height: 10, borderRadius: 5, bgcolor: 'rgba(255,255,255,.18)', '& .MuiLinearProgress-bar': { bgcolor: pct === 100 ? '#4cc29a' : '#d9b43a', borderRadius: 5 } }} />
        <Box sx={{ display: 'grid', gap: 3, gridTemplateColumns: { xs: grandes ? '1fr' : '1fr 1fr', md: 'repeat(2, auto)', xl: 'repeat(4, auto)' }, columnGap: { xs: 1.5, md: 3 }, rowGap: { xs: 2, md: 3 }, justifyContent: 'start', mt: 2.5 }}>
          {([['PARTE ESPERADO', d.partes.esperado], ['PARTE PRESENTE', d.partes.presente], ['PARTE QUE FALTA', d.partes.falta], [movil ? 'SIN ESTAR PREVISTOS' : 'LLEGARON SIN ESTAR PREVISTOS', d.partes.adicionales]] as [string, Parte][]).map(([t, x]) => (
            <Box key={t} sx={{ minWidth: 0 }}><Typography sx={{ fontSize: { xs: 9.5, sm: 11.5 }, letterSpacing: { xs: 0.5, sm: 1.5 }, opacity: 0.7, fontWeight: 600, mb: 0.6, lineHeight: 1.3 }}>{t} · {x.total}</Typography><ParteDisplay onDark parte={x} size={movil && !grandes ? 'sm' : 'md'} /></Box>
          ))}
        </Box>
      </Paper>

      {/* Búsqueda rápida + adicionar */}
      <Box sx={{ display: 'flex', gap: 1.5, flexWrap: 'wrap', flexDirection: { xs: 'column', sm: 'row' } }}>
        <TextField size="small" placeholder={movil ? 'Buscar nombre, cédula o grado' : 'Buscar por nombre, cédula o grado (TC, MY, SI…)'} value={q} onChange={(e) => setQ(e.target.value)} sx={{ flex: 1, minWidth: { sm: 260 }, bgcolor: 'background.paper' }}
          InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> }} />
        {puede && abierta && <Button variant="contained" color="secondary" startIcon={<PersonAddIcon />} onClick={() => setAgregar(true)}>{movil ? 'Agregar a quien llegó (no previsto)' : 'Agregar a quien llegó sin estar previsto'}</Button>}
      </Box>

      {/* Parte de cada tipo de novedad: al pulsar, se muestra quiénes son */}
      {(d.novedades_por_tipo.length > 0 || d.partes_aparte.length > 0) && (
        <Box>
          <Typography sx={{ fontWeight: 700, color: 'primary.main', mb: 1 }}>Novedades por tipo <Typography component="span" color="text.secondary" sx={{ fontSize: 12.5 }}>· pulse un parte para ver quiénes lo componen</Typography></Typography>
          <Box sx={{ display: 'grid', gap: 1.2, gridTemplateColumns: { xs: 'repeat(2, minmax(0, 1fr))', md: 'repeat(2, 1fr)', xl: 'repeat(3, 1fr)' } }}>
            {[...d.partes_aparte, ...d.novedades_por_tipo].map((t) => (
              <Paper key={t.tipo} variant="outlined" onClick={() => setTipoSel(tipoSel === t.tipo ? '' : t.tipo)}
                sx={{ p: { xs: 1, sm: 1.4 }, cursor: 'pointer', minWidth: 0, borderColor: tipoSel === t.tipo ? 'primary.main' : 'divider', borderWidth: tipoSel === t.tipo ? 2 : 1,
                  borderLeft: `5px solid ${t.color ?? '#7a8794'}`, '&:hover': { boxShadow: 2 } }}>
                <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 0.8, mb: 0.6, flexWrap: 'wrap' }}>
                  <Typography sx={{ fontWeight: 700, fontSize: { xs: 12.5, sm: 14 }, flex: '1 1 60%', minWidth: 0, lineHeight: 1.25, overflowWrap: 'anywhere' }}>{t.nombre}</Typography>
                  <Chip size="small" variant="outlined" label={`${t.total}${t.presentes ? ` · ${t.presentes} ✓` : ''}`} sx={{ height: 22 }} />
                </Box>
                {t.aparte && <Chip size="small" color="secondary" label="Parte aparte" sx={{ height: 20, mb: 0.6, fontSize: 11 }} />}
                <ParteDisplay parte={t.parte} size={movil ? 'sm' : 'md'} />
              </Paper>
            ))}
          </Box>
        </Box>
      )}
      {tipoSel && <Alert severity="info" variant="outlined" action={<Button size="small" onClick={() => setTipoSel('')}>Quitar filtro</Button>} sx={{ py: 0 }}>Mostrando solo los funcionarios con novedad «{[...d.partes_aparte, ...d.novedades_por_tipo].find((t) => t.tipo === tipoSel)?.nombre}».</Alert>}

      <Tabs value={tipoSel ? false : tab} onChange={(_, v) => { setTab(v); setTipoSel('') }} variant="scrollable" scrollButtons="auto" allowScrollButtonsMobile sx={{ minHeight: 44, '& .MuiTab-root': { minHeight: 44, px: { xs: 1.5, sm: 2 }, fontSize: { xs: 13, sm: 14 } } }}>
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
            sx={{ p: { xs: 1, sm: 1.4 }, display: 'grid', gridTemplateColumns: 'auto auto minmax(0, 1fr) auto', columnGap: { xs: 1, sm: 1.5 }, rowGap: 0.6, alignItems: 'center', cursor: puede && abierta ? 'pointer' : 'default', borderColor: p.presente ? C.green : 'divider',
              bgcolor: p.presente ? (t) => (t.palette.mode === 'dark' ? 'rgba(42,140,106,.16)' : '#eaf6f0') : 'background.paper', '&:hover': puede && abierta ? { boxShadow: 2 } : {} }}>
            {p.presente ? <CheckCircleIcon sx={{ color: C.green, fontSize: { xs: 28, sm: 30 } }} /> : <RadioButtonUncheckedIcon sx={{ color: 'text.disabled', fontSize: { xs: 28, sm: 30 } }} />}
            <Typography sx={{ fontWeight: 800, minWidth: { xs: 34, sm: 52 }, fontSize: { xs: 14, sm: 16 } }}>{p.grado}</Typography>
            <Box sx={{ minWidth: 0 }}>
              <Typography sx={{ fontWeight: 600, fontSize: { xs: 14, sm: 16 }, lineHeight: 1.25, overflowWrap: 'anywhere' }}>{p.nombre}</Typography>
              <Typography color="text.secondary" sx={{ fontSize: 12.5 }}>{p.grupo ?? 'sin grupo'} · turno {p.turno ?? '—'}{p.presente ? ` · ${hora(p.hora)} · ${p.marcado_por}` : ''}</Typography>
            </Box>
            {can('novedades') && abierta ? <Tooltip title="Registrar novedad a este funcionario"><IconButton size="small" aria-label="Registrar novedad" onClick={(e) => { e.stopPropagation(); abrirNovedad(p) }}><EventNoteIcon fontSize="small" /></IconButton></Tooltip> : <span />}
            {(p.novedad || p.origen === 'adicional' || p.origen === 'aparte') && (
              <Box sx={{ gridColumn: { xs: '1 / -1', sm: '3 / 4' }, display: 'flex', gap: 0.6, flexWrap: 'wrap', minWidth: 0 }}>
                {p.novedad && <Chip size="small" color={p.origen === 'con_novedad' ? 'error' : 'warning'} variant="outlined" label={p.novedad} sx={{ maxWidth: '100%', '& .MuiChip-label': { overflow: 'hidden', textOverflow: 'ellipsis' } }} />}
                {p.origen === 'adicional' && <Chip size="small" color="info" variant="outlined" label="Sin estar previsto" />}
                {p.origen === 'aparte' && <Chip size="small" color="secondary" variant="outlined" label="Parte aparte" />}
              </Box>
            )}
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
