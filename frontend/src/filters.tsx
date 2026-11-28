import { useMemo } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Accordion, AccordionDetails, AccordionSummary, Box, Button, Chip, MenuItem, Paper, Checkbox, ListItemText, TextField, InputAdornment, Typography } from '@mui/material'
import ExpandMoreIcon from '@mui/icons-material/ExpandMore'
import { useMovil } from './responsive'
import SearchIcon from '@mui/icons-material/Search'
import FilterAltOutlinedIcon from '@mui/icons-material/FilterAltOutlined'
import type { Facetas } from './types'

export const SEP = '|'
/** Claves que viajan al backend como filtros combinables (varios valores separados por '|'). */
export const KEYS = ['categoria', 'grado', 'grupo', 'turno', 'aptitud', 'novedad', 'novedad_tipo', 'estado_novedad', 'disponible', 'q'] as const

export function useFilters() {
  const [sp, setSp] = useSearchParams()
  const get = (k: string) => (sp.get(k) ? sp.get(k)!.split(SEP).filter(Boolean) : [])
  const params = useMemo(() => {
    const o: Record<string, string> = {}
    KEYS.forEach((k) => { const v = sp.get(k); if (v) o[k] = v })
    return o
  }, [sp])
  const set = (k: string, vals: string[]) => setSp((p) => {
    const n = new URLSearchParams(p); vals.length ? n.set(k, vals.join(SEP)) : n.delete(k); n.delete('page'); return n
  }, { replace: true })
  const clear = () => setSp((p) => { const n = new URLSearchParams(p); KEYS.forEach((k) => n.delete(k)); n.delete('page'); return n }, { replace: true })
  const count = Object.keys(params).length
  return { sp, setSp, get, set, clear, params, count, key: JSON.stringify(params) }
}
export type Filters = ReturnType<typeof useFilters>

type Opt = { valor: string; nombre?: string; cantidad?: number }

function Multi({ f, k, label, opts, width = 170 }: { f: Filters; k: string; label: string; opts: Opt[]; width?: number }) {
  const sel = f.get(k)
  const name = (v: string) => opts.find((o) => o.valor === v)?.nombre ?? v
  return (
    <TextField select size="small" label={label} value={sel} sx={{ minWidth: { xs: 0, sm: width }, maxWidth: { xs: 'none', sm: 280 }, width: { xs: '100%', sm: 'auto' }, bgcolor: 'background.paper' }}
      onChange={(e) => f.set(k, Array.isArray(e.target.value) ? (e.target.value as string[]) : [e.target.value as string])}
      InputLabelProps={{ shrink: true }}
      SelectProps={{ multiple: true, displayEmpty: true, renderValue: (v) => ((v as string[]).length ? (v as string[]).map(name).join(', ') : <span style={{ opacity: 0.55 }}>Todos</span>),
        MenuProps: { PaperProps: { sx: { maxHeight: 360 } } } }}>
      {opts.map((o) => (
        <MenuItem key={o.valor} value={o.valor} dense>
          <Checkbox size="small" checked={sel.includes(o.valor)} />
          <ListItemText primary={`${o.nombre ?? o.valor}${o.cantidad != null ? ` (${o.cantidad})` : ''}`} primaryTypographyProps={{ fontSize: 13 }} />
        </MenuItem>
      ))}
    </TextField>
  )
}

/** Barra de filtros combinables: Y entre campos, O entre los valores de un mismo campo. */
export default function FilterBar({ f, fac, search = true }: { f: Filters; fac: Facetas | null; search?: boolean }) {
  const q = f.sp.get('q') ?? ''
  const extra = f.sp.get('estado_novedad')
  const movil = useMovil()
  const cuerpo = (
    <>
      <Box sx={{ display: { xs: 'grid', sm: 'flex' }, gridTemplateColumns: '1fr 1fr', gap: 1.2, flexWrap: 'wrap', alignItems: 'center' }}>
        {!movil && <FilterAltOutlinedIcon fontSize="small" color="primary" />}
        {search && (
          <TextField size="small" placeholder="Nombre o cédula" value={q} onChange={(e) => f.set('q', e.target.value ? [e.target.value] : [])}
            sx={{ width: { xs: '100%', sm: 190 }, gridColumn: { xs: '1 / -1', sm: 'auto' }, bgcolor: 'background.paper' }}
            InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> }} />
        )}
        {fac && <>
          <Multi f={f} k="categoria" label="Categoría" opts={fac.categoria} width={170} />
          <Multi f={f} k="grado" label="Grado" opts={fac.grado} width={110} />
          <Multi f={f} k="grupo" label="Grupo" opts={fac.grupo} width={130} />
          <Multi f={f} k="turno" label="Turno de descanso" opts={fac.turno} width={150} />
          <Multi f={f} k="aptitud" label="Aptitud" opts={fac.aptitud} width={130} />
          <Multi f={f} k="novedad_tipo" label="Tipo de novedad" opts={fac.novedad_tipo} width={150} />
          <Multi f={f} k="novedad" label="Novedad" opts={[{ valor: 'con', nombre: 'Con novedad' }, { valor: 'sin', nombre: 'Sin novedad' }, ...fac.novedad]} width={150} />
        </>}
        <Multi f={f} k="disponible" label="Disponibilidad" width={150}
          opts={[{ valor: 'true', nombre: 'Disponibles' }, { valor: 'false', nombre: 'Fuera de disponibilidad' }]} />
        {extra && <Chip size="small" sx={{ gridColumn: '1 / -1' }} label={`Estado de novedad: ${extra}`} onDelete={() => f.set('estado_novedad', [])} />}
        {f.count > 0 && <Button size="small" onClick={f.clear} sx={{ gridColumn: '1 / -1' }}>Limpiar ({f.count})</Button>}
      </Box>
      {f.count > 0 && <Typography color="text.secondary" sx={{ fontSize: 11.5, mt: 0.8 }}>Los filtros se combinan: se cumplen todos los campos a la vez; dentro de un campo basta uno de los valores marcados.</Typography>}
    </>
  )
  if (movil) return (
    <Accordion variant="outlined" disableGutters sx={{ borderColor: 'divider', '&:before': { display: 'none' } }} defaultExpanded={false}>
      <AccordionSummary expandIcon={<ExpandMoreIcon />}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}><FilterAltOutlinedIcon fontSize="small" color="primary" /><Typography sx={{ fontWeight: 600 }}>Filtros</Typography>{f.count > 0 && <Chip size="small" color="primary" label={f.count} />}</Box>
      </AccordionSummary>
      <AccordionDetails sx={{ pt: 0 }}>{cuerpo}</AccordionDetails>
    </Accordion>
  )
  return <Paper variant="outlined" sx={{ p: 1.6, borderColor: 'divider' }}>{cuerpo}</Paper>
}
