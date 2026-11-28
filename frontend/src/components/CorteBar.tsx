import { Box, Button, TextField, Tooltip } from '@mui/material'
import { useAuth, hoyISO } from '../auth'
import { useMovil } from '../responsive'

/** Fecha y hora de corte con las que se calculan novedades y partes. */
export default function CorteBar() {
  const { fecha, setFecha, esHoy, irAHoy, hora, setHora } = useAuth()
  const movil = useMovil()
  const esDia = fecha === hoyISO()
  return (
    <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', flexWrap: 'wrap', width: { xs: '100%', md: 'auto' } }}>
      {!esHoy && <Button size="small" variant="contained" color="warning" onClick={irAHoy} sx={{ width: { xs: '100%', md: 'auto' } }}>Volver a hoy · ahora</Button>}
      <Tooltip title={esHoy ? 'Día con el que se calculan las novedades y los partes (hoy)' : 'ATENCIÓN: no está viendo el día de hoy. Los partes corresponden a la fecha elegida.'}>
        <TextField size="small" type="date" label={movil ? (esDia ? 'Fecha · hoy' : 'Fecha · NO es hoy') : (esDia ? 'Fecha de corte · hoy' : 'Fecha de corte · NO es hoy')}
          value={fecha} onChange={(e) => setFecha(e.target.value || hoyISO())} color={esDia ? 'primary' : 'warning'} focused={!esDia} InputLabelProps={{ shrink: true }}
          sx={{ flex: { xs: '1 1 0', md: 'none' }, minWidth: 0, width: { md: 200 } }} />
      </Tooltip>
      <Tooltip title="Las novedades con horas (p. ej. un permiso de 07:00 a 17:00) cuentan según esta hora. Vacío = la hora actual de hoy (o el inicio del día si la fecha no es hoy).">
        <TextField size="small" type="time" label={hora ? 'Hora de corte' : movil ? 'Hora · ' + (esDia ? 'ahora' : 'inicio') : (esDia ? 'Hora · ahora' : 'Hora · inicio del día')} value={hora ?? ''}
          onChange={(e) => setHora(e.target.value || null)} color={hora ? 'warning' : 'primary'} focused={!!hora} InputLabelProps={{ shrink: true }}
          sx={{ flex: { xs: '1 1 0', md: 'none' }, minWidth: 0, width: { md: 150 } }}
          InputProps={{ endAdornment: hora ? <Button size="small" onClick={() => setHora(null)} sx={{ minWidth: 0, px: 0.5 }}>Ahora</Button> : undefined }} />
      </Tooltip>
    </Box>
  )
}
