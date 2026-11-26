import { createTheme } from '@mui/material/styles'

export const C = {
  navy: '#0f2238', navy2: '#17304d', green: '#2a8c6a', gold: '#c9a227', red: '#b5483d', amber: '#d08c1c',
  blue: '#2f6f9f', slate: '#6b7a8c', bg: '#eef1f5', line: '#dde3ea', ink: '#1b2733',
}
export const CAT_COLORS = ['#17304d', '#2f6f9f', '#2a8c6a', '#c9a227', '#7a8794']

export const theme = createTheme({
  palette: {
    primary: { main: C.navy2 }, secondary: { main: C.green }, background: { default: C.bg },
    error: { main: C.red }, warning: { main: C.amber }, success: { main: C.green }, text: { primary: C.ink },
  },
  shape: { borderRadius: 10 },
  typography: {
    fontFamily: 'Inter, system-ui, sans-serif',
    h4: { fontWeight: 700, letterSpacing: -0.5 }, h5: { fontWeight: 700 }, h6: { fontWeight: 600 },
    button: { textTransform: 'none', fontWeight: 600 },
  },
  components: {
    MuiPaper: { styleOverrides: { root: { backgroundImage: 'none' } } },
    MuiTableCell: { styleOverrides: { head: { fontWeight: 700, background: '#f6f8fa', whiteSpace: 'nowrap' } } },
  },
})
