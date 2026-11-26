import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Box, Button, Chip, InputAdornment, MenuItem, Paper, Table, TableBody, TableCell, TableContainer, TableHead, TablePagination, TableRow, TableSortLabel, TextField, Typography } from '@mui/material'
import SearchIcon from '@mui/icons-material/Search'
import { api, errMsg } from '../api'
import { useAuth } from '../auth'
import type { Facetas, Funcionario } from '../types'
import FuncionarioDrawer from '../components/FuncionarioDrawer'
import { ErrorBox, EstadoChip } from '../components/ui'
import { C } from '../theme'

const FILTROS = ['q', 'grado', 'categoria', 'grupo', 'aptitud', 'turno', 'novedad', 'novedad_tipo', 'estado_novedad', 'disponible'] as const
const COLS: [string, string][] = [['GR', 'Grado'], ['APELLIDOS Y NOMBRES', 'Nombre'], ['CÉDULA', 'Cédula'], ['CELULAR', 'Celular'], ['GRUPO', 'Grupo'], ['APTITUD', 'Aptitud'], ['T. DESCANSO', 'Turno'], ['NOVEDAD', 'Novedad']]

export default function Personal() {
  const { fecha } = useAuth()
  const [sp, setSp] = useSearchParams()
  const [fac, setFac] = useState<Facetas | null>(null)
  const [data, setData] = useState<{ total: number; items: Funcionario[] }>({ total: 0, items: [] })
  const [sel, setSel] = useState<Funcionario | null>(null)
  const [err, setErr] = useState('')
  const [q, setQ] = useState(sp.get('q') ?? '')
  const page = +(sp.get('page') ?? 0); const size = +(sp.get('size') ?? 25)
  const sort = sp.get('sort') ?? ''; const order = sp.get('order') ?? 'asc'

  const set = (k: string, v: string) => setSp((p) => { const n = new URLSearchParams(p); v ? n.set(k, v) : n.delete(k); if (k !== 'page') n.delete('page'); return n }, { replace: true })

  useEffect(() => { api.get('/personal/facetas', { params: { fecha } }).then((r) => setFac(r.data)).catch((e) => setErr(errMsg(e))) }, [fecha])
  useEffect(() => { const t = setTimeout(() => q !== (sp.get('q') ?? '') && set('q', q), 350); return () => clearTimeout(t) }, [q])

  const cargar = useCallback(() => {
    const params: Record<string, string | number> = { fecha, page: page + 1, size }
    FILTROS.forEach((k) => { const v = sp.get(k); if (v) params[k] = v })
    if (sort) { params.sort = sort; params.order = order }
    api.get('/personal', { params }).then((r) => { setData(r.data); setErr('') }).catch((e) => setErr(errMsg(e)))
  }, [sp, fecha])
  useEffect(cargar, [cargar])

  const activos = FILTROS.filter((k) => sp.get(k) && k !== 'q')
  const sel_ = (k: string, label: string, opts: { valor: string; nombre?: string; cantidad?: number }[]) => (
    <TextField select size="small" label={label} value={sp.get(k) ?? ''} onChange={(e) => set(k, e.target.value)} sx={{ minWidth: 140, bgcolor: 'background.paper' }}>
      <MenuItem value="">Todos</MenuItem>
      {opts.map((o) => <MenuItem key={o.valor} value={o.valor}>{o.nombre ?? o.valor}{o.cantidad != null ? ` (${o.cantidad})` : ''}</MenuItem>)}
    </TextField>
  )

  return (
    <Box sx={{ display: 'grid', gap: 2 }}>
      <ErrorBox msg={err} />
      <Paper variant="outlined" sx={{ p: 2, borderColor: 'divider', display: 'flex', gap: 1.5, flexWrap: 'wrap', alignItems: 'center' }}>
        <TextField size="small" placeholder="Buscar por nombre o cédula" value={q} onChange={(e) => setQ(e.target.value)} sx={{ minWidth: 260, bgcolor: 'background.paper' }}
          InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> }} />
        {fac && <>
          {sel_('categoria', 'Categoría', fac.categoria)}
          {sel_('grado', 'Grado', fac.grado)}
          {sel_('grupo', 'Grupo', fac.grupo)}
          {sel_('aptitud', 'Aptitud', fac.aptitud)}
          {sel_('turno', 'Turno descanso', fac.turno)}
          {sel_('novedad', 'Novedad', [{ valor: 'con', nombre: 'Con novedad' }, { valor: 'sin', nombre: 'Sin novedad' }, ...fac.novedad])}
          {sel_('novedad_tipo', 'Tipo novedad', fac.novedad_tipo)}
        </>}
        <TextField select size="small" label="Disponibilidad" value={sp.get('disponible') ?? ''} onChange={(e) => set('disponible', e.target.value)} sx={{ minWidth: 150, bgcolor: 'background.paper' }}>
          <MenuItem value="">Todos</MenuItem><MenuItem value="true">Disponibles</MenuItem><MenuItem value="false">Fuera de disponibilidad</MenuItem>
        </TextField>
        {(activos.length > 0 || q) && <Button onClick={() => { setQ(''); setSp({}, { replace: true }) }}>Limpiar</Button>}
      </Paper>
      {sp.get('estado_novedad') && <Box><Chip label={`Estado de novedad: ${sp.get('estado_novedad')}`} onDelete={() => set('estado_novedad', '')} /></Box>}

      <Paper variant="outlined" sx={{ borderColor: 'divider' }}>
        <Box sx={{ px: 2, pt: 1.5 }}><Typography sx={{ fontWeight: 600 }}>{data.total} funcionarios</Typography></Box>
        <TableContainer sx={{ maxHeight: '62vh' }}>
          <Table size="small" stickyHeader>
            <TableHead><TableRow>
              {COLS.map(([k, l]) => (
                <TableCell key={k} sortDirection={sort === k ? (order as 'asc' | 'desc') : false}>
                  <TableSortLabel active={sort === k} direction={sort === k ? (order as 'asc' | 'desc') : 'asc'}
                    onClick={() => setSp((p) => { const n = new URLSearchParams(p); n.set('sort', k); n.set('order', sort === k && order === 'asc' ? 'desc' : 'asc'); return n }, { replace: true })}>{l}</TableSortLabel>
                </TableCell>
              ))}
              <TableCell>Estado</TableCell>
            </TableRow></TableHead>
            <TableBody>
              {data.items.map((f) => (
                <TableRow key={f.id} hover onClick={() => setSel(f)} sx={{ cursor: 'pointer' }}>
                  {COLS.map(([k]) => <TableCell key={k} sx={k === 'GR' ? { fontWeight: 700 } : undefined}>{f.datos[k] ?? '—'}</TableCell>)}
                  <TableCell><EstadoChip n={f.novedad} disponible={f.disponible} /></TableCell>
                </TableRow>
              ))}
              {!data.items.length && <TableRow><TableCell colSpan={COLS.length + 1} align="center" sx={{ py: 6, color: 'text.secondary' }}>Sin resultados con los filtros actuales</TableCell></TableRow>}
            </TableBody>
          </Table>
        </TableContainer>
        <TablePagination component="div" count={data.total} page={page} rowsPerPage={size} rowsPerPageOptions={[10, 25, 50, 100]}
          onPageChange={(_, p) => set('page', String(p))} onRowsPerPageChange={(e) => setSp((p) => { const n = new URLSearchParams(p); n.set('size', e.target.value); n.delete('page'); return n })}
          labelRowsPerPage="Filas" labelDisplayedRows={({ from, to, count }) => `${from}–${to} de ${count}`} />
      </Paper>
      <FuncionarioDrawer f={sel} columnas={fac?.columnas ?? []} onClose={() => setSel(null)} onSaved={(f) => { setSel(f); cargar() }} />
    </Box>
  )
}
