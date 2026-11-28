import { useMediaQuery, useTheme } from '@mui/material'

/** true en pantallas de celular (< 600 px). */
export const useMovil = () => useMediaQuery(useTheme().breakpoints.down('sm'))
