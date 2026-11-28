import { useEffect, useState } from 'react'
import { api } from '../api'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { AppBar, Avatar, Box, Button, Divider, Drawer, IconButton, List, ListItemButton, ListItemIcon, ListItemText, TextField, Toolbar, Tooltip, Typography, useMediaQuery } from '@mui/material'
import DashboardIcon from '@mui/icons-material/SpaceDashboardOutlined'
import PeopleIcon from '@mui/icons-material/GroupsOutlined'
import EventNoteIcon from '@mui/icons-material/EventNoteOutlined'
import QueryStatsIcon from '@mui/icons-material/QueryStatsOutlined'
import HistoryIcon from '@mui/icons-material/HistoryOutlined'
import TableChartIcon from '@mui/icons-material/TableChartOutlined'
import FactCheckIcon from '@mui/icons-material/FactCheckOutlined'
import RuleIcon from '@mui/icons-material/RuleOutlined'
import LogoutIcon from '@mui/icons-material/LogoutOutlined'
import MenuIcon from '@mui/icons-material/Menu'
import { useAuth, hoyISO } from '../auth'
import ModeToggle from './ModeToggle'
import { C } from '../theme'

const W = 244
const NAV = [
  { to: '/', label: 'Panel principal', icon: <DashboardIcon />, perm: 'leer' },
  { to: '/personal', label: 'Personal', icon: <PeopleIcon />, perm: 'leer' },
  { to: '/novedades', label: 'Novedades', icon: <EventNoteIcon />, perm: 'leer' },
  { to: '/partes', label: 'Consulta de partes', icon: <QueryStatsIcon />, perm: 'leer' },
  { to: '/formaciones', label: 'Formaciones', icon: <FactCheckIcon />, perm: 'leer' },
  { to: '/reglas', label: 'Reglas de novedades', icon: <RuleIcon />, perm: 'reglas' },
  { to: '/auditoria', label: 'Auditoría', icon: <HistoryIcon />, perm: 'auditoria' },
  { to: '/archivo', label: 'Archivo Excel', icon: <TableChartIcon />, perm: 'leer' },
]

export default function Layout() {
  const { user, logout, can, fecha, setFecha, esHoy, irAHoy, hora, setHora } = useAuth()
  const [open, setOpen] = useState(false)
  const mobile = useMediaQuery('(max-width:900px)')
  const loc = useLocation()
  const nav = useNavigate()
  // sin Excel cargado, todo conduce a la pantalla de carga
  useEffect(() => { api.get('/archivo/estado').then((r) => { if (!r.data.cargado && loc.pathname !== '/archivo') nav('/archivo', { replace: true }) }).catch(() => {}) }, [loc.pathname])
  const titulo = NAV.find((n) => (n.to === '/' ? loc.pathname === '/' : loc.pathname.startsWith(n.to)))?.label ?? ''

  const menu = (
    <Box sx={{ height: '100%', bgcolor: C.navy, color: '#cfd8e3', display: 'flex', flexDirection: 'column' }}>
      <Box sx={{ p: 2.5, pb: 2 }}>
        <Typography sx={{ fontWeight: 800, fontSize: 24, letterSpacing: 2, color: '#fff' }}>
          OS<span style={{ color: C.gold }}>OFTIC</span>
        </Typography>
        <Typography sx={{ fontSize: 11, opacity: 0.6, letterSpacing: 0.6 }}>GESTIÓN Y CONTROL DEL PERSONAL · OFTIC</Typography>
      </Box>
      <Divider sx={{ borderColor: 'rgba(255,255,255,.08)' }} />
      <List sx={{ px: 1.2, py: 1.5, flex: 1 }}>
        {NAV.filter((n) => can(n.perm)).map((n) => (
          <ListItemButton key={n.to} component={NavLink} to={n.to} end={n.to === '/'} onClick={() => setOpen(false)}
            sx={{ borderRadius: 2, mb: 0.5, color: 'inherit',
              '&.active': { bgcolor: 'rgba(42,140,106,.22)', color: '#fff', boxShadow: `inset 3px 0 0 ${C.gold}` },
              '&:hover': { bgcolor: 'rgba(255,255,255,.06)' } }}>
            <ListItemIcon sx={{ color: 'inherit', minWidth: 38 }}>{n.icon}</ListItemIcon>
            <ListItemText primary={n.label} primaryTypographyProps={{ fontSize: 14, fontWeight: 500 }} />
          </ListItemButton>
        ))}
      </List>
      <Box sx={{ p: 2, display: 'flex', alignItems: 'center', gap: 1.2, borderTop: '1px solid rgba(255,255,255,.08)' }}>
        <Avatar sx={{ bgcolor: C.green, width: 34, height: 34, fontSize: 14 }}>{user?.name[0]}</Avatar>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography noWrap sx={{ fontSize: 13, color: '#fff', fontWeight: 600 }}>{user?.name}</Typography>
          <Typography sx={{ fontSize: 11, opacity: 0.6 }}>{user?.role.replace('_', ' ')}</Typography>
        </Box>
        <Tooltip title="Cerrar sesión"><IconButton onClick={logout} sx={{ color: '#cfd8e3' }}><LogoutIcon fontSize="small" /></IconButton></Tooltip>
      </Box>
    </Box>
  )

  return (
    <Box sx={{ display: 'flex', minHeight: '100vh' }}>
      <Drawer variant={mobile ? 'temporary' : 'permanent'} open={mobile ? open : true} onClose={() => setOpen(false)}
        sx={{ width: mobile ? 0 : W, '& .MuiDrawer-paper': { width: W, border: 0 } }}>{menu}</Drawer>
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <AppBar position="sticky" elevation={0} sx={{ bgcolor: 'background.paper', color: 'text.primary', borderBottom: 1, borderColor: 'divider' }}>
          <Toolbar sx={{ gap: 1.5 }}>
            {mobile && <IconButton onClick={() => setOpen(true)}><MenuIcon /></IconButton>}
            <Typography variant="h6" sx={{ flex: 1 }}>{titulo}</Typography>
            {!esHoy && <Button size="small" variant="contained" color="warning" onClick={irAHoy}>Volver a hoy · ahora</Button>}
            <Tooltip title={esHoy ? 'Día con el que se calculan las novedades y los partes (hoy)' : 'ATENCIÓN: no está viendo el día de hoy. Los partes corresponden a la fecha elegida.'}>
              <TextField size="small" type="date" label={esHoy ? 'Fecha de corte · hoy' : 'Fecha de corte · NO es hoy'} value={fecha} onChange={(e) => setFecha(e.target.value || hoyISO())}
                color={esHoy ? 'primary' : 'warning'} focused={!esHoy} InputLabelProps={{ shrink: true }} sx={{ width: 200 }} />
            </Tooltip>
            <Tooltip title="Las novedades con horas (p. ej. un permiso de 07:00 a 17:00) cuentan según esta hora. Vacío = la hora actual de hoy (o el inicio del día si la fecha no es hoy).">
              <TextField size="small" type="time" label={hora ? 'Hora de corte' : (fecha === hoyISO() ? 'Hora · ahora' : 'Hora · inicio del día')} value={hora ?? ''}
                onChange={(e) => setHora(e.target.value || null)} color={hora ? 'warning' : 'primary'} focused={!!hora} InputLabelProps={{ shrink: true }} sx={{ width: 150 }}
                InputProps={{ endAdornment: hora ? <Button size="small" onClick={() => setHora(null)} sx={{ minWidth: 0, px: 0.5 }}>Ahora</Button> : undefined }} />
            </Tooltip>
            <ModeToggle />
          </Toolbar>
        </AppBar>
        <Box component="main" sx={{ p: { xs: 2, md: 3 }, maxWidth: 1700, mx: 'auto' }}><Outlet key={`${fecha}|${hora ?? 'auto'}`} /></Box>
      </Box>
    </Box>
  )
}
