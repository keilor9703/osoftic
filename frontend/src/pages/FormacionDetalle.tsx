import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Alert, Autocomplete, Box, Button, Chip, IconButton, InputAdornment, Tooltip, LinearProgress, Paper, Tab, Tabs, TextField, Typography } from '@mui/material'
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
import EventNoteIcon from '@mui/icons-material/EventNoteOutlined'
import { ErrorBox } from '../components/ui'
import { C } from '../theme'

interface Persona { funcionario_id: string; nombre: string; grado: string; grupo: string | null; turno: string | null; novedad: string | null; origen: 'esperado' | 'con_novedad' | 'adicional'; presente: boolean; hora: string | null; marcado_por: string | null }
interface Det {
  congelada: boolean
  formacion: { id: number; nombre: string; fecha: string; estado: string; descripcion: string | null; filtros: Record<string, string[]> }
  resumen: { esperados: number; presentes_esperados: number; faltan: number; con_novedad: number; presentes_con_novedad: number; adicionales: number; presentes_total: number }
  partes: { esperado: Parte; presente: Parte; falta: Parte }; personas: Persona[]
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
  const [opts, setOpts] = useState<Funcionario[]>([])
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
      const okTab = tab === 'faltan' ? p.origen === 'esperado' && !p.presente : tab === 'presentes' ? p.presente : tab === 'novedad' ? p.origen === 'con_novedad' && !p.presente : true
      return okTab && (!t || p.nombre?.toUpperCase().includes(t) || p.funcionario_id.includes(t) || p.grado?.toUpperCase() === t)
    })
  }, [d, tab, q])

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
        : <Alert severity="success" variant="outlined" sx={{ py: 0 }}>En vivo: la lista se recalcula sola con el personal y las novedades vigentes el {f.fecha.split('-').reverse().join('/')}. Quien reciba una novedad que lo excluye pasa a «Con novedad»; las marcas de llegada se conservan.</Alert>}
      <Box sx={{ display: 'flex', gap: 1.5, alignItems: 'center', flexWrap: 'wrap' }}>
        <Button startIcon={<ArrowBackIcon />} onClick={() => nav('/formaciones')}>Formaciones</Button>
        <Box sx={{ flex: 1, minWidth: 200 }}>
          <Typography variant="h6">{f.nombre} <Chip size="small" sx={{ ml: 1 }} label={abierta ? 'En curso' : 'Cerrada'} color={abierta ? 'success' : 'default'} /></Typography>
          <Typography color="text.secondary" sx={{ fontSize: 13 }}>{f.fecha.split('-').reverse().join('/')} · {filtroTxt}{f.descripcion ? ` · ${f.descripcion}` : ''}</Typography>
        </Box>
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
        <Box sx={{ display: 'grid', gap: 3, gridTemplateColumns: { xs: '1fr', md: 'repeat(3, auto)' }, justifyContent: 'start', mt: 2.5 }}>
          {([['PARTE ESPERADO', d.partes.esperado], ['PARTE PRESENTE', d.partes.presente], ['PARTE QUE FALTA', d.partes.falta]] as [string, Parte][]).map(([t, x]) => (
            <Box key={t}><Typography sx={{ fontSize: 11.5, letterSpacing: 1.5, opacity: 0.7, fontWeight: 600, mb: 0.6 }}>{t} · {x.total}</Typography><ParteDisplay onDark parte={x} size="md" /></Box>
          ))}
        </Box>
      </Paper>

      {/* Búsqueda rápida + adicionar */}
      <Box sx={{ display: 'flex', gap: 1.5, flexWrap: 'wrap' }}>
        <TextField size="small" placeholder="Buscar por nombre, cédula o grado (TC, MY, SI…)" value={q} onChange={(e) => setQ(e.target.value)} sx={{ flex: 1, minWidth: 260, bgcolor: 'background.paper' }}
          InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> }} />
        {puede && abierta && (
          <Autocomplete size="small" sx={{ width: 340, bgcolor: 'background.paper' }} options={opts} filterOptions={(x) => x} value={null} blurOnSelect clearOnBlur
            onInputChange={(_, v) => v.length > 1 && api.get('/personal', { params: { q: v, size: 12 } }).then((r) => setOpts(r.data.items))}
            onChange={(_, v) => v && accion(() => api.post(`/formaciones/${id}/adicionar`, { funcionario_id: v.id }))}
            getOptionLabel={(o) => `${o.datos['GR']} ${o.datos['APELLIDOS Y NOMBRES']}`} noOptionsText="Escriba 2 letras del nombre o cédula"
            renderInput={(p) => <TextField {...p} label="Agregar a alguien que no estaba en la lista" />} />
        )}
      </Box>

      <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable" scrollButtons="auto">
        <Tab value="faltan" label={`Faltan (${r.faltan})`} />
        <Tab value="presentes" label={`Presentes (${r.presentes_total})`} />
        <Tab value="novedad" label={`Con novedad (${r.con_novedad - r.presentes_con_novedad})`} />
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
            {p.origen === 'adicional' && <Chip size="small" color="info" variant="outlined" label="Adicional" />}
            {p.presente && <Typography sx={{ fontSize: 12, color: 'text.secondary', minWidth: 90, textAlign: 'right' }}>{hora(p.hora)} · {p.marcado_por}</Typography>}
            {can('novedades') && abierta && <Tooltip title="Registrar novedad a este funcionario"><IconButton size="small" onClick={(e) => { e.stopPropagation(); abrirNovedad(p) }}><EventNoteIcon fontSize="small" /></IconButton></Tooltip>}
          </Paper>
        ))}
        {!lista.length && <Typography color="text.secondary" sx={{ py: 5, textAlign: 'center' }}>{tab === 'faltan' && !q ? '¡Todos los esperados ya llegaron!' : 'Sin resultados'}</Typography>}
      </Box>
      <NovedadDialog open={!!nov} funcionario={nov} usados={usados} inicioDefault={f.fecha} onClose={() => setNov(null)} onSaved={() => { setNov(null); cargar() }} />
    </Box>
  )
}
