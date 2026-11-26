import { IconButton, Tooltip } from '@mui/material'
import DarkModeIcon from '@mui/icons-material/DarkModeOutlined'
import LightModeIcon from '@mui/icons-material/LightModeOutlined'
import { useColorMode } from '../colorMode'

export default function ModeToggle() {
  const { mode, toggle } = useColorMode()
  return (
    <Tooltip title={mode === 'dark' ? 'Cambiar a tono claro' : 'Cambiar a tono oscuro'}>
      <IconButton onClick={toggle} aria-label="Cambiar tono claro u oscuro">{mode === 'dark' ? <LightModeIcon /> : <DarkModeIcon />}</IconButton>
    </Tooltip>
  )
}
