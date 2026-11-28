import { useCallback, useEffect, useState } from 'react'
import { Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, InputAdornment, Paper, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, ToggleButton, ToggleButtonGroup, Tooltip, Typography } from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import EditIcon from '@mui/icons-material/EditOutlined'
import DoneIcon from '@mui/icons-material/TaskAltOutlined'
import SearchIcon from '@mui/icons-material/Search'
import { api, errMsg, isConflict } from '../api'
import { useAuth } from '../auth'
import type { Funcionario } from '../types'
import NovedadDialog from '../components/NovedadDialog'
import { ErrorBox, EstadoChip, fmtFecha } from '../components/ui'
import { C } from '../theme'

interface Tipo { id: string; nombre: string; color: string }

export default function Novedades() {
  const { fecha, can } = useAuth()
  const puede = can('novedades')
  const [items, setItems] = useState<Funcionario[]>([])
  const [tipos, setTipos] = useState<Tipo[]>([]); const [usados, setUsados] = useState<string[]>([])
  const [estado, setEstado] = useState('activas'); const [tipo, setTipo] = useState(''); const [q, setQ] = useState('')
  const [dlg, setDlg] = useState<{ open: boolean; f: Funcionario | null }>({ open: false, f: null })
  const [fin, setFin] = useState<Funcionario | null>(null)
  const [err, setErr] = useState(''); const [msg, setMsg] = useState('')

  const cargar = useCallback(() => {
    api.get('/novedades', { params: { fecha, estado: estado || undefined, tipo: tipo || undefined, q: q || undefined } })
      .then((r) => { setItems(r.data.items); setErr('') }).catch((e) => setErr(errMsg(e)))
    api.get('/novedades-catalogo').then((r) => { setTipos(r.data.tipos); setUsados(r.data.usados) })
  }, [fecha, estado, tipo, q])
  useEffect(() => { const t = setTimeout(cargar, 250); return () => clearTimeout(t) }, [cargar])

  const finalizar = async () => {
    if (!fin) return
    try { await api.post(`/novedades/${encodeURIComponent(fin.id)}/finalizar`, { version: fin.version }, { params: { fecha } }); setMsg(`Novedad de ${fin.datos['APELLIDOS Y NOMBRES']} finalizada`); setFin(null); cargar() }
    catch (e) { setErr(isConflict(e) ? 'El registro cambió. Recargue la lista.' : errMsg(e)); setFin(null); cargar() }
  }

  return (
    <Box sx={{ display: 'grid', gap: 2 }}>
      <ErrorBox msg={err} />
      {msg && <Alert severity="success" onClose={() => setMsg('')}>{msg}. Partes e indicadores recalculados.</Alert>}
      <Paper variant="outlined" sx={{ p: 2, borderColor: 'divider', display: 'flex', gap: 2, flexWrap: 'wrap', alignItems: 'center' }}>
        <ToggleButtonGroup size="small" exclusive value={estado} onChange={(_, v) => v !== null && setEstado(v)}>
          <ToggleButton value="activas">Activas</ToggleButton><ToggleButton value="por_vencer">Por vencer</ToggleButton>
          <ToggleButton value="programada">Programadas</ToggleButton><ToggleButton value="vencida">Vencidas</ToggleButton><ToggleButton value="">Todas</ToggleButton>
        </ToggleButtonGroup>
        <TextField size="small" placeholder="Buscar funcionario o novedad" value={q} onChange={(e) => setQ(e.target.value)} sx={{ minWidth: 240, bgcolor: 'background.paper' }}
          InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> }} />
        <Box sx={{ flex: 1 }} />
        {puede && <Button variant="contained" startIcon={<AddIcon />} onClick={() => setDlg({ open: true, f: null })} sx={{ bgcolor: C.green }}>Registrar novedad</Button>}
      </Paper>
      <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
        <Chip label="Todos los tipos" color={tipo ? 'default' : 'primary'} onClick={() => setTipo('')} />
        {tipos.map((t) => <Chip key={t.id} label={t.nombre} onClick={() => setTipo(t.id === tipo ? '' : t.id)} variant={tipo === t.id ? 'filled' : 'outlined'}
          sx={{ borderColor: t.color, ...(tipo === t.id ? { bgcolor: t.color, color: '#fff' } : { color: t.color }) }} />)}
      </Box>
      <Paper variant="outlined" sx={{ borderColor: 'divider' }}>
        <Box sx={{ px: 2, pt: 1.5 }}><Typography sx={{ fontWeight: 600 }}>{items.length} novedades</Typography></Box>
        <TableContainer sx={{ maxHeight: '64vh' }}>
          <Table size="small" stickyHeader>
            <TableHead><TableRow>
              <TableCell>Grado</TableCell><TableCell>Funcionario</TableCell><TableCell>Grupo</TableCell><TableCell>Novedad</TableCell><TableCell>Tipo</TableCell>
              <TableCell>Inicio</TableCell><TableCell align="right">Días</TableCell><TableCell>Último día</TableCell><TableCell>Se presenta</TableCell><TableCell>Estado</TableCell>{puede && <TableCell align="right">Acciones</TableCell>}
            </TableRow></TableHead>
            <TableBody>
              {items.map((f) => (
                <TableRow key={f.id} hover>
                  <TableCell sx={{ fontWeight: 700 }}>{f.datos['GR']}</TableCell><TableCell>{f.datos['APELLIDOS Y NOMBRES']}</TableCell><TableCell>{f.datos['GRUPO'] ?? '—'}</TableCell>
                  <TableCell>{f.novedad.texto}</TableCell><TableCell>{f.novedad.tipo}</TableCell>
                  <TableCell>{fmtFecha(f.novedad.inicio)}</TableCell><TableCell align="right">{f.novedad.dias ?? '—'}</TableCell>
                  <TableCell>{fmtFecha(f.novedad.ultimo_dia)}</TableCell>
                  <TableCell>{fmtFecha(f.novedad.fin)}{f.novedad.dias_para_inicio != null ? <Typography component="div" sx={{ fontSize: 11, color: 'text.secondary' }}>inicia en {f.novedad.dias_para_inicio} d</Typography> : f.novedad.dias_restantes != null && f.novedad.dias_restantes > 0 ? <Typography component="div" sx={{ fontSize: 11, color: 'text.secondary' }}>en {f.novedad.dias_restantes} d</Typography> : null}</TableCell>
                  <TableCell><EstadoChip n={f.novedad} disponible={f.disponible} /></TableCell>
                  {puede && <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                    <Tooltip title="Modificar"><IconButton size="small" onClick={() => setDlg({ open: true, f })}><EditIcon fontSize="small" /></IconButton></Tooltip>
                    <Tooltip title="Finalizar novedad"><IconButton size="small" color="success" onClick={() => setFin(f)}><DoneIcon fontSize="small" /></IconButton></Tooltip>
                  </TableCell>}
                </TableRow>
              ))}
              {!items.length && <TableRow><TableCell colSpan={11} align="center" sx={{ py: 6, color: 'text.secondary' }}>No hay novedades con este filtro</TableCell></TableRow>}
            </TableBody>
          </Table>
        </TableContainer>
      </Paper>

      <NovedadDialog open={dlg.open} funcionario={dlg.f} usados={usados} onClose={() => setDlg({ open: false, f: null })} onSaved={() => { setMsg('Novedad guardada'); cargar() }} />
      <Dialog open={!!fin} onClose={() => setFin(null)}>
        <DialogTitle>Finalizar novedad</DialogTitle>
        <DialogContent>
          <Typography>¿Finalizar «{fin?.novedad.texto}» de <b>{fin?.datos['APELLIDOS Y NOMBRES']}</b>? Se limpiarán novedad, inicio, días y presentación, y el funcionario volverá a la fuerza disponible. El cambio queda en auditoría.</Typography>
        </DialogContent>
        <DialogActions sx={{ p: 2 }}><Button onClick={() => setFin(null)}>Cancelar</Button><Button variant="contained" color="success" onClick={finalizar}>Finalizar</Button></DialogActions>
      </Dialog>
    </Box>
  )
}
