import { useCallback, useEffect, useState } from 'react'
import { Box, Button, Chip, MenuItem, Paper, Table, TableBody, TableCell, TableContainer, TableHead, TablePagination, TableRow, TableSortLabel, Typography } from '@mui/material'
import { api, errMsg } from '../api'
import { useAuth } from '../auth'
import { useMovil } from '../responsive'
import TextField from '@mui/material/TextField'
import AddIcon from '@mui/icons-material/PersonAddAlt1Outlined'
import type { Facetas, Funcionario, Parte } from '../types'
import FilterBar, { useFilters } from '../filters'
import FuncionarioDrawer from '../components/FuncionarioDrawer'
import AltaDialog from '../components/AltaDialog'
import ParteDisplay from '../components/ParteDisplay'
import { ErrorBox, EstadoChip } from '../components/ui'
import { C } from '../theme'

const COLS: [string, string][] = [['GR', 'Grado'], ['APELLIDOS Y NOMBRES', 'Nombre'], ['CÉDULA', 'Cédula'], ['CELULAR', 'Celular'], ['GRUPO', 'Grupo'], ['APTITUD', 'Aptitud'], ['T. DESCANSO', 'Turno'], ['NOVEDAD', 'Novedad']]
interface Resp { total: number; items: Funcionario[]; parte: { efectiva: Parte; disponible: Parte; novedades: Parte } }

export default function Personal() {
  const { fecha, can } = useAuth()
  const movil = useMovil()
  const [alta, setAlta] = useState(false)
  const f = useFilters()
  const { sp, setSp } = f
  const [fac, setFac] = useState<Facetas | null>(null)
  const [data, setData] = useState<Resp | null>(null)
  const [sel, setSel] = useState<Funcionario | null>(null)
  const [err, setErr] = useState('')
  const page = +(sp.get('page') ?? 0); const size = +(sp.get('size') ?? 25)
  const sort = sp.get('sort') ?? ''; const order = sp.get('order') ?? 'asc'
  const setP = (k: string, v: string) => setSp((p) => { const n = new URLSearchParams(p); v ? n.set(k, v) : n.delete(k); if (k !== 'page') n.delete('page'); return n }, { replace: true })

  useEffect(() => { api.get('/personal/facetas', { params: { fecha } }).then((r) => setFac(r.data)).catch((e) => setErr(errMsg(e))) }, [fecha])

  const cargar = useCallback(() => {
    const params: Record<string, string | number> = { ...f.params, fecha, page: page + 1, size }
    const ina = sp.get('inactivos'); if (ina) params.inactivos = ina
    if (sort) { params.sort = sort; params.order = order }
    api.get('/personal', { params }).then((r) => { setData(r.data); setErr('') }).catch((e) => setErr(errMsg(e)))
  }, [f.key, page, size, sort, order, fecha, sp.get('inactivos')])
  useEffect(cargar, [cargar])

  const p = data?.parte
  return (
    <Box sx={{ display: 'grid', gap: 2 }}>
      <ErrorBox msg={err} />
      <Box sx={{ display: 'flex', gap: 1.5, alignItems: 'center', flexWrap: 'wrap', justifyContent: 'space-between', '& > .filtros': { flex: '1 1 100%' } }}>
        <Box sx={{ flex: '1 1 100%' }}><FilterBar f={f} fac={fac} /></Box>
        <TextField select size="small" label="Mostrar" value={sp.get('inactivos') ?? 'no'} InputLabelProps={{ shrink: true }} onChange={(e) => setP('inactivos', e.target.value === 'no' ? '' : e.target.value)} sx={{ flex: { xs: '1 1 0', sm: 'none' }, minWidth: { xs: 0, sm: 150 }, bgcolor: 'background.paper' }}>
          <MenuItem value="no">Personal activo</MenuItem><MenuItem value="solo">Solo inactivos</MenuItem><MenuItem value="todos">Activos e inactivos</MenuItem>
        </TextField>
        {can('personal') && <Button variant="contained" color="secondary" startIcon={<AddIcon />} onClick={() => setAlta(true)} sx={{ flex: { xs: '1 1 0', sm: 'none' } }}>{movil ? 'Agregar' : 'Agregar funcionario'}</Button>}
      </Box>

      {p && (
        <Paper sx={{ p: 2.2, color: '#fff', background: `linear-gradient(150deg, ${C.navy}, ${C.navy2})` }}>
          <Typography sx={{ fontSize: 12, letterSpacing: 2, opacity: 0.7, fontWeight: 600, mb: 1.2 }}>
            PARTE DEL CONJUNTO {f.count ? 'FILTRADO' : 'COMPLETO'} · {p.efectiva.total} FUNCIONARIOS
          </Typography>
          <Box sx={{ display: 'grid', gap: 3, gridTemplateColumns: { xs: '1fr', md: 'repeat(3, auto)' }, columnGap: 2, rowGap: 1.5, justifyContent: 'start' }}>
            {([['Fuerza efectiva', p.efectiva], ['Fuerza disponible', p.disponible], ['Con novedad', p.novedades]] as [string, Parte][]).map(([t, x]) => (
              <Box key={t}>
                <Typography sx={{ fontSize: { xs: 10.5, sm: 12 }, opacity: 0.75, mb: 0.6 }}>{t} · <b>{x.total}</b></Typography>
                <ParteDisplay onDark parte={x} size="md" />
              </Box>
            ))}
          </Box>
        </Paper>
      )}

      <Paper variant="outlined" sx={{ borderColor: 'divider' }}>
        <Box sx={{ px: 2, pt: 1.5 }}><Typography sx={{ fontWeight: 600 }}>{data?.total ?? 0} funcionarios</Typography></Box>
        {movil && (
          <Box sx={{ p: 1, display: 'grid', gap: 0.8 }}>
            {data?.items.map((x) => (
              <Paper key={x.id} variant="outlined" onClick={() => setSel(x)} sx={{ p: 1.2, cursor: 'pointer', borderColor: 'divider', opacity: x.activo === false ? 0.55 : 1 }}>
                <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1 }}>
                  <Typography sx={{ fontWeight: 800, minWidth: 34 }}>{x.datos['GR']}</Typography>
                  <Box sx={{ flex: 1, minWidth: 0 }}>
                    <Typography sx={{ fontWeight: 600, lineHeight: 1.25, overflowWrap: 'anywhere' }}>{x.datos['APELLIDOS Y NOMBRES']}</Typography>
                    <Typography color="text.secondary" sx={{ fontSize: 12.5 }}>{x.datos['GRUPO'] ?? 'sin grupo'} · turno {x.datos['T. DESCANSO'] ?? '—'} · CC {x.datos['CÉDULA']}</Typography>
                  </Box>
                </Box>
                <Box sx={{ mt: 0.8, display: 'flex', gap: 0.8, flexWrap: 'wrap', alignItems: 'center' }}>
                  {x.activo === false ? <Chip size="small" label={`Inactivo${x.baja ? ' · ' + x.baja.motivo : ''}`} /> : <EstadoChip n={x.novedad} disponible={x.disponible} />}
                  {x.novedad.texto && <Typography sx={{ fontSize: 12.5 }} color="text.secondary">{x.novedad.texto}</Typography>}
                </Box>
              </Paper>
            ))}
            {data && !data.items.length && <Typography color="text.secondary" sx={{ py: 4, textAlign: 'center' }}>Sin resultados con los filtros actuales</Typography>}
          </Box>
        )}
        {!movil && <TableContainer sx={{ maxHeight: '58vh' }}>
          <Table size="small" stickyHeader>
            <TableHead><TableRow>
              {COLS.map(([k, l]) => (
                <TableCell key={k} sortDirection={sort === k ? (order as 'asc' | 'desc') : false}>
                  <TableSortLabel active={sort === k} direction={sort === k ? (order as 'asc' | 'desc') : 'asc'}
                    onClick={() => setSp((q) => { const n = new URLSearchParams(q); n.set('sort', k); n.set('order', sort === k && order === 'asc' ? 'desc' : 'asc'); return n }, { replace: true })}>{l}</TableSortLabel>
                </TableCell>
              ))}
              <TableCell>Estado</TableCell>
            </TableRow></TableHead>
            <TableBody>
              {data?.items.map((x) => (
                <TableRow key={x.id} hover onClick={() => setSel(x)} sx={{ cursor: 'pointer', opacity: x.activo === false ? 0.55 : 1 }}>
                  {COLS.map(([k]) => <TableCell key={k} sx={k === 'GR' ? { fontWeight: 700 } : undefined}>{x.datos[k] ?? '—'}</TableCell>)}
                  <TableCell>{x.activo === false ? <Chip size="small" label={`Inactivo${x.baja ? ' · ' + x.baja.motivo : ''}`} /> : <EstadoChip n={x.novedad} disponible={x.disponible} />}</TableCell>
                </TableRow>
              ))}
              {data && !data.items.length && <TableRow><TableCell colSpan={COLS.length + 1} align="center" sx={{ py: 6, color: 'text.secondary' }}>Sin resultados con los filtros actuales</TableCell></TableRow>}
            </TableBody>
          </Table>
        </TableContainer>}
        <TablePagination component="div" count={data?.total ?? 0} page={page} rowsPerPage={size} rowsPerPageOptions={movil ? [10, 25] : [10, 25, 50, 100]}
          onPageChange={(_, n) => setP('page', String(n))} onRowsPerPageChange={(e) => setSp((q) => { const n = new URLSearchParams(q); n.set('size', e.target.value); n.delete('page'); return n })}
          labelRowsPerPage={movil ? '' : 'Filas'} sx={{ '& .MuiTablePagination-toolbar': { flexWrap: 'wrap', justifyContent: 'center' } }} labelDisplayedRows={({ from, to, count }) => `${from}–${to} de ${count}`} />
      </Paper>
      <FuncionarioDrawer f={sel} columnas={fac?.columnas ?? []} onClose={() => setSel(null)} onSaved={(x) => { setSel(x); cargar() }} onDeleted={() => { setSel(null); cargar() }} />
      <AltaDialog open={alta} fac={fac} onClose={() => setAlta(false)} onCreated={() => { cargar(); api.get('/personal/facetas', { params: { fecha } }).then((r) => setFac(r.data)) }} />
    </Box>
  )
}
