import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Alert, Box, Button, Chip, CircularProgress, LinearProgress, Paper, Typography, useTheme } from '@mui/material'
import WarningAmberIcon from '@mui/icons-material/WarningAmberRounded'
import { api, errMsg } from '../api'
import { useAuth } from '../auth'
import type { Dashboard as D, Facetas } from '../types'
import Chart from '../components/Chart'
import ParteDisplay from '../components/ParteDisplay'
import { ErrorBox, Panel, fmtFecha } from '../components/ui'
import FilterBar, { useFilters } from '../filters'
import { C, CAT_COLORS, CAT_COLORS_DARK } from '../theme'

export default function Dashboard() {
  const { fecha } = useAuth()
  const nav = useNavigate()
  const th = useTheme()
  const dark = th.palette.mode === 'dark'
  const bc = th.palette.background.paper
  const CATS = dark ? CAT_COLORS_DARK : CAT_COLORS
  const f = useFilters()
  const [d, setD] = useState<D | null>(null)
  const [fac, setFac] = useState<Facetas | null>(null)
  const [err, setErr] = useState('')
  const [tick, setTick] = useState(0)
  useEffect(() => { const t = setInterval(() => setTick((x) => x + 1), 60000); return () => clearInterval(t) }, [])   // la hora avanza: los permisos por horas entran y salen solos
  useEffect(() => { api.get('/personal/facetas', { params: { fecha } }).then((r) => setFac(r.data)).catch(() => {}) }, [fecha])
  useEffect(() => {
    setErr('')
    api.get('/dashboard', { params: { fecha, ...f.params } }).then((r) => setD(r.data)).catch((e) => setErr(errMsg(e)))
  }, [fecha, f.key, tick])
  // los accesos a Personal conservan los filtros activos y los afinan con lo pulsado
  const go = (q: Record<string, string>) => nav('/personal?' + new URLSearchParams(Object.entries({ ...f.params, ...q }).filter(([, v]) => v) as [string, string][]).toString())

  const opts = useMemo((): Record<string, any> | null => {
    if (!d) return null
    const g = d.graficos
    const base = { textStyle: { fontFamily: 'Inter' }, tooltip: { trigger: 'item' as const } }
    return {
      categoria: { ...base, color: CATS, legend: { bottom: 0, type: 'scroll' as const, textStyle: { fontSize: 11 } },
        series: [{ type: 'pie', radius: ['48%', '72%'], center: ['50%', '45%'], label: { show: false }, itemStyle: { borderColor: bc, borderWidth: 3 },
          data: g.por_categoria.map((c) => ({ name: c.nombre, value: c.cantidad, id: c.id })) }] },
      grado: { ...base, grid: { left: 40, right: 10, top: 20, bottom: 55 }, tooltip: { trigger: 'axis' as const },
        xAxis: { type: 'category' as const, data: g.por_grado.map((x) => x.nombre), axisLabel: { fontSize: 11, interval: 0, rotate: 45 } }, yAxis: { type: 'value' as const },
        series: [{ type: 'bar', barMaxWidth: 28, label: { show: true, position: 'top', fontSize: 10 },
          data: g.por_grado.map((x) => ({ value: x.cantidad, itemStyle: { color: CATS[d.kpis.categorias.findIndex((c) => c.id === x.categoria)] ?? '#9aa5b1', borderRadius: [4, 4, 0, 0] } })) }] },
      grupo: { ...base, tooltip: { trigger: 'axis' as const, axisPointer: { type: 'shadow' as const } }, legend: { top: 0 },
        grid: { left: 70, right: 20, top: 34, bottom: 20 }, yAxis: { type: 'category' as const, inverse: true, data: g.por_grupo.map((x) => x.nombre) }, xAxis: { type: 'value' as const },
        series: [{ name: 'Disponibles', type: 'bar', stack: 't', color: dark ? '#3fb58a' : C.green, data: g.por_grupo.map((x) => x.disponibles) },
          { name: 'Con novedad', type: 'bar', stack: 't', color: C.red, data: g.por_grupo.map((x) => x.novedades) }] },
      turno: { ...base, tooltip: { trigger: 'axis' as const, axisPointer: { type: 'shadow' as const } }, legend: { top: 0, textStyle: { fontSize: 11 } },
        grid: { left: 40, right: 12, top: 38, bottom: 28 }, xAxis: { type: 'category' as const, data: g.por_turno.map((x) => x.nombre), axisLabel: { interval: 0, fontSize: 11, width: 58, overflow: 'truncate' as const } }, yAxis: { type: 'value' as const, minInterval: 1 },
        series: [{ name: 'Disponibles', type: 'bar', stack: 't', color: dark ? '#3fb58a' : C.green, barMaxWidth: 64, label: { show: true, fontSize: 11, color: '#fff' }, data: g.por_turno.map((x) => x.disponibles) },
          { name: 'Con novedad', type: 'bar', stack: 't', color: C.red, barMaxWidth: 64, label: { show: true, fontSize: 11, color: '#fff', formatter: (p: { value: number }) => (p.value ? p.value : '') }, data: g.por_turno.map((x) => x.novedades) }] },
      dispvs: { ...base, color: [C.green, C.red], legend: { bottom: 0, textStyle: { fontSize: 11 } },
        series: [{ type: 'pie', radius: ['48%', '72%'], center: ['50%', '45%'], startAngle: 200, itemStyle: { borderColor: bc, borderWidth: 3 },
          label: { formatter: '{c}\n({d}%)', fontSize: 12, fontWeight: 600 }, data: g.disponibles_vs_novedades.map((x) => ({ name: x.nombre, value: x.cantidad })) }] },
      tipos: { ...base, legend: { bottom: 0, type: 'scroll' as const, textStyle: { fontSize: 11 } }, series: [{ type: 'pie', radius: ['0%', '66%'], center: ['50%', '44%'], roseType: 'radius' as const, itemStyle: { borderRadius: 5, borderColor: bc, borderWidth: 2 },
        label: { formatter: '{c}', fontSize: 12, fontWeight: 600 }, data: g.novedades_por_tipo.map((x) => ({ name: x.nombre, value: x.cantidad, id: x.id, itemStyle: { color: x.color } })) }] },
      evol: { ...base, tooltip: { trigger: 'axis' as const }, grid: { left: 40, right: 20, top: 20, bottom: 30 },
        xAxis: { type: 'category' as const, data: g.evolucion_novedades.map((x) => x.fecha) }, yAxis: { type: 'value' as const, minInterval: 1 },
        series: [{ type: 'line', smooth: true, areaStyle: { opacity: 0.15 }, color: C.blue, data: g.evolucion_novedades.map((x) => x.cambios) }] },
    }
  }, [d, dark])

  if (err) return <ErrorBox msg={err} />
  if (!d || !opts) return <Box sx={{ display: 'grid', placeItems: 'center', height: 300 }}><CircularProgress /></Box>
  const k = d.kpis
  const pct = k.porcentaje_disponibilidad
  const pctColor = pct >= 90 ? C.green : pct >= 75 ? C.amber : C.red
  const al = d.alertas
  const avisos = [
    al.vencidas.total && { t: `${al.vencidas.total} novedades con fecha de fin vencida (ya no excluyen de la disponibilidad)`, q: { estado_novedad: 'vencida' } },
    al.programadas.total && { t: `${al.programadas.total} novedades programadas: aún no inician y hoy no afectan los partes`, q: { estado_novedad: 'programada' } },
    al.por_vencer.total && { t: `${al.por_vencer.total} novedades próximas a finalizar`, q: { estado_novedad: 'por_vencer' } },
    al.novedad_sin_fecha.total && { t: `${al.novedad_sin_fecha.total} novedades sin fecha: se asumen vigentes`, q: { novedad: 'con' } },
    al.novedad_sin_clasificar.total && { t: `${al.novedad_sin_clasificar.total} novedades sin clasificar (se excluyen por prudencia; configure reglas.yaml)`, q: { novedad_tipo: 'SIN_CLASIFICAR' } },
    al.grado_sin_clasificar.total && { t: `${al.grado_sin_clasificar.total} funcionarios con grado no clasificado (fuera de las 5 cifras)`, q: { categoria: '' } },
  ].filter(Boolean) as unknown as { t: string; q: Record<string, string> }[]

  return (
    <Box sx={{ display: 'grid', gap: 2.5 }}>
      <FilterBar f={f} fac={fac} />
      {d.filtros.total_filtrado !== d.filtros.total_sin_filtrar && (
        <Alert severity="info" variant="outlined" action={<Button size="small" onClick={f.clear}>Ver todo</Button>}>
          Vista filtrada: <b>{d.filtros.total_filtrado}</b> de {d.filtros.total_sin_filtrar} funcionarios. Partes, indicadores y gráficos corresponden solo a este conjunto.
        </Alert>
      )}
      {/* HERO: los partes */}
      <Box sx={{ display: 'grid', gap: 2.5, gridTemplateColumns: { xs: '1fr', lg: '1.35fr 1fr' } }}>
        <Paper sx={{ p: { xs: 2.5, md: 3.5 }, color: '#fff', position: 'relative', overflow: 'hidden',
          background: `radial-gradient(700px 300px at 90% -10%, #25587f 0%, transparent 60%), linear-gradient(150deg, ${C.navy}, ${C.navy2})` }}>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 1 }}>
            <Box>
              <Typography sx={{ fontSize: 12, letterSpacing: 2, opacity: 0.7, fontWeight: 600 }}>PARTE · FUERZA DISPONIBLE</Typography>
              <Typography sx={{ fontSize: 13, opacity: 0.6 }}>Corte: {fmtFecha(d.fecha_corte)} {d.hora_corte}</Typography>
            </Box>
            <Chip label={`${k.fuerza_disponible} de ${k.fuerza_efectiva}`} sx={{ bgcolor: 'rgba(255,255,255,.12)', color: '#fff', fontWeight: 700 }} />
          </Box>
          <Box sx={{ my: 2.2 }}><ParteDisplay onDark parte={d.partes.disponible} onSelect={(c) => go({ categoria: c, disponible: 'true' })} /></Box>
          <Box sx={{ borderTop: '1px solid rgba(255,255,255,.14)', pt: 2 }}>
            <Typography sx={{ fontSize: 12, letterSpacing: 2, opacity: 0.7, fontWeight: 600, mb: 1 }}>FUERZA EFECTIVA</Typography>
            <ParteDisplay onDark parte={d.partes.efectiva} size="md" onSelect={(c) => go({ categoria: c })} />
          </Box>
        </Paper>

        <Box sx={{ display: 'grid', gap: 2.5, gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr', lg: '1fr' } }}>
          <Panel title="Disponibilidad">
            <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 1 }}>
              <Typography sx={{ fontSize: 52, fontWeight: 800, color: pctColor, lineHeight: 1 }}>{pct}%</Typography>
              <Typography color="text.secondary" sx={{ fontSize: 13 }}>del personal disponible</Typography>
            </Box>
            <LinearProgress variant="determinate" value={pct} sx={{ height: 10, borderRadius: 5, mt: 1.5, bgcolor: 'action.selected', '& .MuiLinearProgress-bar': { bgcolor: pctColor, borderRadius: 5 } }} />
            <Box sx={{ display: 'flex', justifyContent: 'space-between', mt: 1.5, fontSize: 13 }}>
              <span onClick={() => go({ disponible: 'false' })} style={{ cursor: 'pointer', color: C.red, fontWeight: 600 }}>{k.fuera_de_disponibilidad} fuera de disponibilidad</span>
              <span onClick={() => nav('/novedades')} style={{ cursor: 'pointer', color: C.blue, fontWeight: 600 }}>{k.con_novedad} con novedad</span>
            </Box>
          </Panel>
          <Panel title="Parte de novedades">
            <ParteDisplay parte={d.partes.novedades} size="md" />
            <Typography color="text.secondary" sx={{ fontSize: 12, mt: 1 }}>Funcionarios con novedad vigente por categoría</Typography>
          </Panel>
        </Box>
      </Box>

      {/* KPIs por categoría */}
      <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: 'repeat(2,1fr)', md: 'repeat(5,1fr)' } }}>
        {k.categorias.map((c, i) => {
          const disp = d.partes.disponible.categorias[i].cantidad
          return (
            <Paper key={c.id} variant="outlined" onClick={() => go({ categoria: c.id })}
              sx={{ p: 2, cursor: 'pointer', borderColor: 'divider', borderTop: `4px solid ${CATS[i]}`, '&:hover': { boxShadow: 3 } }}>
              <Typography sx={{ fontSize: 12, color: 'text.secondary', fontWeight: 600 }}>{c.nombre}</Typography>
              <Typography sx={{ fontSize: 34, fontWeight: 800, lineHeight: 1.15 }}>{c.cantidad}</Typography>
              <LinearProgress variant="determinate" value={c.cantidad ? (100 * disp) / c.cantidad : 0}
                sx={{ height: 5, borderRadius: 3, bgcolor: 'action.selected', '& .MuiLinearProgress-bar': { bgcolor: CATS[i] } }} />
              <Typography sx={{ fontSize: 11, color: 'text.secondary', mt: 0.5 }}>{disp} disponibles</Typography>
            </Paper>
          )
        })}
      </Box>

      {/* Alertas operativas */}
      {avisos.length > 0 && (
        <Panel title={<Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}><WarningAmberIcon sx={{ color: C.amber }} fontSize="small" /> Requiere atención del Oficial de Semana</Box>}>
          <Box sx={{ display: 'grid', gap: 0.8 }}>
            {avisos.map((a) => (
              <Alert key={a.t} severity="warning" variant="outlined" sx={{ py: 0 }}
                action={a.q.categoria === '' ? undefined : <Button size="small" onClick={() => go(a.q)}>Ver</Button>}>{a.t}</Alert>
            ))}
          </Box>
        </Panel>
      )}

      {/* Gráficos interactivos */}
      <Box sx={{ display: 'grid', gap: 2.5, gridTemplateColumns: { xs: '1fr', lg: 'repeat(3,1fr)' } }}>
        <Panel title="Personal por categoría"><Chart option={opts.categoria} onClick={(p) => go({ categoria: p.data.id })} /></Panel>
        <Panel title="Disponibles frente a novedades"><Chart option={opts.dispvs} onClick={(p) => go({ disponible: p.dataIndex === 0 ? 'true' : 'false' })} /></Panel>
        <Panel title="Distribución de novedades vigentes">
          {d.graficos.novedades_por_tipo.length ? <Chart option={opts.tipos} onClick={(p) => go({ novedad_tipo: p.data.id })} /> : <Typography color="text.secondary" sx={{ py: 8, textAlign: 'center' }}>Sin novedades vigentes</Typography>}
        </Panel>
      </Box>
      <Box sx={{ display: 'grid', gap: 2.5, gridTemplateColumns: { xs: '1fr', lg: '1fr 1fr' } }}>
        <Panel title="Personal por grado"><Chart option={opts.grado} height={340} onClick={(p) => go({ grado: p.name })} /></Panel>
        <Panel title="Personal por grupo de trabajo"><Chart option={opts.grupo} height={Math.max(340, d.graficos.por_grupo.length * 24)} onClick={(p) => go({ grupo: p.name, ...(p.seriesName === 'Disponibles' ? { disponible: 'true' } : { disponible: 'false' }) })} /></Panel>
      </Box>
      <Box sx={{ display: 'grid', gap: 2.5, gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: '1fr 1fr' } }}>
      <Panel title="Personal por turno de descanso · pulse una barra para ver quiénes son">
        {d.graficos.por_turno.length ? <Chart option={opts.turno} height={300}
          onClick={(p) => p.name !== 'SIN TURNO' && go({ turno: p.name, disponible: p.seriesName === 'Disponibles' ? 'true' : 'false' })} /> : <Typography color="text.secondary" sx={{ py: 6, textAlign: 'center' }}>Sin datos de turno</Typography>}
      </Panel>
      <Panel title="Evolución de las novedades registradas">
        {d.graficos.evolucion_suficiente ? <Chart option={opts.evol} height={220} /> : (
          <Typography color="text.secondary" sx={{ fontSize: 14 }}>Aún no hay historial suficiente. La evolución se construye con los cambios de novedad registrados en OSOFTIC (se muestra desde 2 días con registros).</Typography>
        )}
      </Panel>
      </Box>
    </Box>
  )
}
