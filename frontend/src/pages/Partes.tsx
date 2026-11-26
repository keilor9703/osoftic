import { useEffect, useMemo, useState } from 'react'
import { Box, Button, Chip, MenuItem, Paper, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Typography, useTheme } from '@mui/material'
import DownloadIcon from '@mui/icons-material/FileDownloadOutlined'
import { api, download, errMsg } from '../api'
import { useAuth } from '../auth'
import type { Facetas, Funcionario, Parte } from '../types'
import Chart from '../components/Chart'
import ParteDisplay from '../components/ParteDisplay'
import { ErrorBox, EstadoChip, Panel } from '../components/ui'
import FilterBar, { useFilters } from '../filters'
import { C, CAT_COLORS, CAT_COLORS_DARK } from '../theme'

interface Criterio { id: string; nombre: string; descripcion?: string; parametro?: string | null }
interface Res {
  criterio: Criterio & { valor?: string }; parte: Parte; valores_disponibles: { valor: string; cantidad: number }[] | null; funcionarios: Funcionario[]
}

export default function Partes() {
  const { fecha, can } = useAuth()
  const f = useFilters()
  const [fac, setFac] = useState<Facetas | null>(null)
  const [crit, setCrit] = useState<Criterio[]>([]); const [id, setId] = useState('disponible'); const [valor, setValor] = useState('')
  const [res, setRes] = useState<Res | null>(null); const [catSel, setCatSel] = useState(''); const [err, setErr] = useState('')
  const th = useTheme()
  const dark = th.palette.mode === 'dark'
  const bc = th.palette.background.paper
  const CATS = dark ? CAT_COLORS_DARK : CAT_COLORS
  const actual = crit.find((c) => c.id === id)

  useEffect(() => { api.get('/personal/facetas', { params: { fecha } }).then((r) => setFac(r.data)).catch(() => {}) }, [fecha])
  useEffect(() => { api.get('/partes/criterios').then((r) => setCrit(r.data)).catch((e) => setErr(errMsg(e))) }, [])
  useEffect(() => {
    if (!actual) return
    if (actual.parametro && !valor) { // listar valores disponibles sin pedir parte
      api.get(`/partes/${id}`, { params: { ...f.params, fecha, valor: '__' } }).then((r) => setRes(r.data)).catch(() => {}); return
    }
    api.get(`/partes/${id}`, { params: { ...f.params, fecha, valor: valor || undefined } }).then((r) => { setRes(r.data); setErr('') }).catch((e) => setErr(errMsg(e)))
  }, [id, valor, fecha, actual, f.key])

  const opt = useMemo(() => res && ({
    textStyle: { fontFamily: 'Inter' }, tooltip: { trigger: 'axis' as const }, grid: { left: 40, right: 10, top: 20, bottom: 40 },
    xAxis: { type: 'category' as const, data: res.parte.categorias.map((c) => c.nombre), axisLabel: { fontSize: 11, interval: 0 } }, yAxis: { type: 'value' as const, minInterval: 1 },
    series: [{ type: 'bar', barMaxWidth: 46, label: { show: true, position: 'top' }, data: res.parte.categorias.map((c, i) => ({ value: c.cantidad, itemStyle: { color: CATS[i], borderRadius: [5, 5, 0, 0] } })) }],
  }), [res, dark])
  const optDisp = useMemo(() => {
    if (!res) return null
    const d = res.funcionarios.filter((f) => f.disponible).length
    return { tooltip: { trigger: 'item' as const }, color: [C.green, C.red], series: [{ type: 'pie', radius: ['55%', '80%'], itemStyle: { borderColor: bc, borderWidth: 3 }, label: { formatter: '{b}: {c}', fontSize: 11 },
      data: [{ name: 'Disponibles', value: d }, { name: 'Fuera de disp.', value: res.funcionarios.length - d }] }] }
  }, [res, dark])

  const lista = (res?.funcionarios ?? []).filter((f) => !catSel || f.categoria === catSel)
  const necesitaValor = !!actual?.parametro && !valor
  const exportar = () => download(`/export/parte/${id}`, { ...f.params, fecha, valor: valor || undefined }, `parte_${id}.xlsx`).catch((e) => setErr(errMsg(e)))

  return (
    <Box sx={{ display: 'grid', gap: 2.5 }}>
      <ErrorBox msg={err} />
      <Paper variant="outlined" sx={{ p: 2, borderColor: 'divider', display: 'flex', gap: 2, flexWrap: 'wrap', alignItems: 'center' }}>
        <TextField select size="small" label="Criterio de parte" value={id} onChange={(e) => { setId(e.target.value); setValor(''); setRes(null); setCatSel('') }} sx={{ minWidth: 280, bgcolor: 'background.paper' }}>
          {crit.map((c) => <MenuItem key={c.id} value={c.id}>{c.nombre}</MenuItem>)}
        </TextField>
        {actual?.parametro && (
          <TextField select size="small" label={`Valor (${actual.parametro})`} value={valor} onChange={(e) => setValor(e.target.value)} sx={{ minWidth: 220, bgcolor: 'background.paper' }}>
            {(res?.valores_disponibles ?? []).map((v) => <MenuItem key={v.valor} value={v.valor}>{v.valor} ({v.cantidad})</MenuItem>)}
          </TextField>
        )}
        <Box sx={{ flex: 1 }} />
        {can('exportar') && <Button startIcon={<DownloadIcon />} variant="outlined" onClick={exportar} disabled={necesitaValor}>Exportar a Excel</Button>}
      </Paper>
      <FilterBar f={f} fac={fac} />
      {actual?.descripcion && <Typography color="text.secondary" sx={{ mt: -1 }}>{actual.descripcion}</Typography>}

      {necesitaValor ? <Typography color="text.secondary">Seleccione un valor para calcular el parte.</Typography> : res && (
        <>
          <Box sx={{ display: 'grid', gap: 2.5, gridTemplateColumns: { xs: '1fr', lg: '1.2fr 1fr 1fr' } }}>
            <Paper sx={{ p: 3, color: '#fff', background: `linear-gradient(150deg, ${C.navy}, ${C.navy2})` }}>
              <Typography sx={{ fontSize: 12, letterSpacing: 2, opacity: 0.7, fontWeight: 600 }}>{res.criterio.nombre.toUpperCase()}{valor ? ` · ${valor}` : ''}</Typography>
              <Box sx={{ my: 2 }}><ParteDisplay onDark parte={res.parte} onSelect={(c) => setCatSel(catSel === c ? '' : c)} /></Box>
              <Typography sx={{ opacity: 0.8 }}>Total: <b>{res.parte.total}</b> funcionarios{res.parte.sin_clasificar ? ` · ${res.parte.sin_clasificar} con grado sin clasificar` : ''}</Typography>
            </Paper>
            <Panel title="Desglose por categoría">{opt && <Chart option={opt} height={230} />}</Panel>
            <Panel title="Disponibilidad dentro del parte">{optDisp && <Chart option={optDisp} height={230} />}</Panel>
          </Box>
          <Paper variant="outlined" sx={{ borderColor: 'divider' }}>
            <Box sx={{ px: 2, pt: 1.5, display: 'flex', gap: 1, flexWrap: 'wrap', alignItems: 'center' }}>
              <Typography sx={{ fontWeight: 600, mr: 1 }}>Relación de funcionarios ({lista.length})</Typography>
              <Chip size="small" label={`Todos (${res.funcionarios.length})`} color={catSel ? 'default' : 'primary'} onClick={() => setCatSel('')} />
              {res.parte.categorias.map((c) => <Chip key={c.id} size="small" label={`${c.nombre} (${c.cantidad})`} color={catSel === c.id ? 'primary' : 'default'} variant={catSel === c.id ? 'filled' : 'outlined'} onClick={() => setCatSel(catSel === c.id ? '' : c.id)} />)}
            </Box>
            <TableContainer sx={{ maxHeight: '55vh' }}>
              <Table size="small" stickyHeader>
                <TableHead><TableRow><TableCell>Grado</TableCell><TableCell>Funcionario</TableCell><TableCell>Cédula</TableCell><TableCell>Grupo</TableCell><TableCell>Turno</TableCell><TableCell>Novedad</TableCell><TableCell>Estado</TableCell></TableRow></TableHead>
                <TableBody>
                  {lista.map((f) => (
                    <TableRow key={f.id} hover>
                      <TableCell sx={{ fontWeight: 700 }}>{f.datos['GR']}</TableCell><TableCell>{f.datos['APELLIDOS Y NOMBRES']}</TableCell><TableCell>{f.datos['CÉDULA']}</TableCell>
                      <TableCell>{f.datos['GRUPO'] ?? '—'}</TableCell><TableCell>{f.datos['T. DESCANSO'] ?? '—'}</TableCell><TableCell>{f.novedad.texto ?? '—'}</TableCell>
                      <TableCell><EstadoChip n={f.novedad} disponible={f.disponible} /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>
        </>
      )}
    </Box>
  )
}
