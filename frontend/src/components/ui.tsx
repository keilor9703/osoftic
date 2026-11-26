import { Alert, Box, Chip, Paper, Typography } from '@mui/material'
import type { ReactNode } from 'react'
import type { Novedad } from '../types'
import { C } from '../theme'

export function Panel({ title, action, children, sx }: { title?: ReactNode; action?: ReactNode; children: ReactNode; sx?: object }) {
  return (
    <Paper variant="outlined" sx={{ p: 2.2, borderColor: C.line, ...sx }}>
      {(title || action) && (
        <Box sx={{ display: 'flex', alignItems: 'center', mb: 1, gap: 1 }}>
          <Typography component="div" sx={{ fontWeight: 700, fontSize: 14, flex: 1, color: C.navy2 }}>{title}</Typography>{action}
        </Box>
      )}
      {children}
    </Paper>
  )
}

export function EstadoChip({ n, disponible }: { n: Novedad; disponible?: boolean }) {
  if (!n.texto) return <Chip size="small" label="Disponible" sx={{ bgcolor: '#e3f3ec', color: C.green, fontWeight: 600 }} />
  const map = { vigente: ['En novedad', '#fdecea', C.red], por_vencer: ['Por vencer', '#fff4dc', C.amber], vencida: ['Vencida', '#eceff3', C.slate] } as const
  const [label, bg, fg] = map[n.estado ?? 'vigente']
  return (
    <Chip size="small" label={label} sx={{ bgcolor: n.efecto === 'no_excluye' && n.estado !== 'vencida' ? '#e8f0f8' : bg,
      color: n.efecto === 'no_excluye' && n.estado !== 'vencida' ? C.blue : fg, fontWeight: 600 }}
      title={disponible ? 'Sigue disponible' : 'Fuera de la fuerza disponible'} />
  )
}

export const ErrorBox = ({ msg }: { msg: string }) => (msg ? <Alert severity="error" sx={{ mb: 2 }}>{msg}</Alert> : null)

export const fmtFecha = (s?: string | null) => (s ? s.split('-').reverse().join('/') : '—')
