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

export function EstadoChip({ n, disponible }: { n: Novedad; disponible?: boolean }) {
  if (!n.texto) return <Chip size="small" label="Disponible" sx={{ bgcolor: alpha(C.green, 0.16), color: 'success.main', fontWeight: 600 }} />
  const map = { vigente: ['En novedad', C.red], por_vencer: ['Por vencer', C.amber], vencida: ['Vencida', C.slate] } as const
  const [label, fg] = map[n.estado ?? 'vigente']
  const admin = n.efecto === 'no_excluye' && n.estado !== 'vencida'
  const color = admin ? C.blue : fg
  return (
    <Chip size="small" label={label} sx={{ bgcolor: alpha(color, 0.16), color, filter: 'saturate(1.2) brightness(1.05)', fontWeight: 600 }}
      title={disponible ? 'Sigue disponible' : 'Fuera de la fuerza disponible'} />
  )
}

export const ErrorBox = ({ msg }: { msg: string }) => (msg ? <Alert severity="error" sx={{ mb: 2 }}>{msg}</Alert> : null)

export const fmtFecha = (s?: string | null) => (s ? s.split('-').reverse().join('/') : '—')
