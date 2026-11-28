import { Alert, alpha, Box, Chip, Paper, Typography } from '@mui/material'
import type { ReactNode } from 'react'
import type { Novedad } from '../types'
import { C } from '../theme'

export function Panel({ title, action, children, sx }: { title?: ReactNode; action?: ReactNode; children: ReactNode; sx?: object }) {
  return (
    <Paper variant="outlined" sx={{ p: 2.2, borderColor: 'divider', ...sx }}>
      {(title || action) && (
        <Box sx={{ display: 'flex', alignItems: 'center', mb: 1, gap: 1 }}>
          <Typography component="div" sx={{ fontWeight: 700, fontSize: 14, flex: 1, color: 'primary.main' }}>{title}</Typography>{action}
        </Box>
      )}
      {children}
    </Paper>
  )
}

/** Estado de disponibilidad: deja claro si la novedad EXCLUYE o no de la fuerza disponible. */
export function EstadoChip({ n }: { n: Novedad; disponible?: boolean }) {
  let label: string, color: string, tip: string
  if (n.texto && n.efecto === 'ignora') { label = 'Sin efecto en el parte'; color = C.slate; tip = 'Esta novedad está configurada como «no cuenta como novedad»' }
  else if (!n.texto) { label = 'Disponible'; color = C.green; tip = 'Sin novedad: cuenta en la fuerza disponible' }
  else if (n.estado === 'programada') { label = `Programada · inicia en ${n.dias_para_inicio} d`; color = C.blue; tip = 'Aún no inicia: hoy cuenta como disponible y no como novedad' }
  else if (n.estado === 'vencida') { label = 'Novedad vencida'; color = C.slate; tip = 'La fecha de fin ya pasó: cuenta como disponible. Finalice o actualice la novedad.' }
  else if (n.efecto === 'no_excluye') { label = 'Disponible · con novedad'; color = C.blue; tip = 'Novedad administrativa que NO excluye: cuenta en la fuerza disponible' }
  else if (n.estado === 'por_vencer') { label = 'No disponible · termina pronto'; color = C.amber; tip = 'Novedad que excluye de la fuerza disponible; el funcionario se presenta en pocos días' }
  else { label = 'No disponible'; color = C.red; tip = 'Novedad que excluye de la fuerza disponible' }
  return <Chip size="small" label={label} title={tip} sx={{ bgcolor: alpha(color, 0.16), color, filter: 'saturate(1.2) brightness(1.05)', fontWeight: 600 }} />
}

export const ErrorBox = ({ msg }: { msg: string }) => (msg ? <Alert severity="error" sx={{ mb: 2 }}>{msg}</Alert> : null)

/** '2026-11-28' -> '28/11/2026'; '2026-11-28T07:00' -> '28/11/2026 07:00' */
export const fmtFecha = (s?: string | null) => {
  if (!s) return '—'
  const [d, h] = s.split('T')
  return d.split('-').reverse().join('/') + (h ? ` ${h.slice(0, 5)}` : '')
}
