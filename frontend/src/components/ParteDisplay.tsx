import { Box, Typography } from '@mui/material'
import type { Parte } from '../types'
import { useTheme } from '@mui/material'
import { CAT_COLORS, CAT_COLORS_DARK } from '../theme'

const SHORT = ['OF', 'NE', 'PT', 'PP', 'CIV']

/** Representación institucional del parte: cinco cifras separadas por guiones, cada una rotulada. */
export default function ParteDisplay({ parte, size = 'lg', onSelect, onDark }: { parte: Parte; size?: 'lg' | 'md'; onSelect?: (categoria: string) => void; onDark?: boolean }) {
  const dark = useTheme().palette.mode === 'dark'
  const colors = onDark || dark ? CAT_COLORS_DARK : CAT_COLORS
  const big = size === 'lg'
  return (
    <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: big ? 1.2 : 0.8, flexWrap: 'wrap' }}>
      {parte.categorias.map((c, i) => (
        <Box key={c.id} sx={{ display: 'flex', alignItems: 'flex-start', gap: big ? 1.2 : 0.8 }}>
          <Box title={c.nombre} onClick={onSelect ? () => onSelect(c.id) : undefined}
            sx={{ textAlign: 'center', cursor: onSelect ? 'pointer' : 'default', '&:hover .num': onSelect ? { color: 'secondary.light' } : {} }}>
            <Typography className="num" sx={{ fontFamily: '"JetBrains Mono", monospace', fontWeight: 700, lineHeight: 1,
              fontSize: big ? { xs: 34, md: 52 } : 28, color: 'inherit', transition: 'color .15s' }}>{c.cantidad}</Typography>
            <Box sx={{ height: 3, borderRadius: 2, mt: 0.6, bgcolor: colors[i] }} />
            <Typography sx={{ fontSize: big ? 11 : 10, letterSpacing: 1, opacity: 0.75, mt: 0.5, fontWeight: 600 }}>{SHORT[i] ?? c.nombre}</Typography>
          </Box>
          {i < parte.categorias.length - 1 && (
            <Typography sx={{ fontFamily: '"JetBrains Mono", monospace', fontSize: big ? { xs: 28, md: 44 } : 24, opacity: 0.35, lineHeight: 1 }}>-</Typography>
          )}
        </Box>
      ))}
    </Box>
  )
}
