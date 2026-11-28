import { createTheme } from '@mui/material/styles'

export const C = {
  navy: '#0f2238', navy2: '#17304d', green: '#2a8c6a', gold: '#c9a227', red: '#b5483d', amber: '#d08c1c',
  blue: '#2f6f9f', slate: '#6b7a8c', bg: '#eef1f5', line: '#dde3ea', ink: '#1b2733',
}
export const CAT_COLORS = ['#17304d', '#2f6f9f', '#2a8c6a', '#c9a227', '#7a8794']
export const CAT_COLORS_DARK = ['#5f93c9', '#4a9bd1', '#3fb58a', '#d9b43a', '#8f9bab']

export type Mode = 'light' | 'dark'

export const makeTheme = (mode: Mode) => {
  const dark = mode === 'dark'
  return createTheme({
    palette: {
      mode,
      primary: { main: dark ? '#7fb0e0' : C.navy2 },
      secondary: { main: C.green },
      background: dark ? { default: '#0c141d', paper: '#15202c' } : { default: C.bg, paper: '#ffffff' },
      divider: dark ? '#26354a' : C.line,
      error: { main: dark ? '#e0766a' : C.red }, warning: { main: dark ? '#e0a23a' : C.amber }, success: { main: dark ? '#4cc29a' : C.green },
      text: dark ? { primary: '#e6edf5', secondary: '#9fb0c3' } : { primary: C.ink },
    },
    shape: { borderRadius: 10 },
    typography: {
      fontFamily: 'Inter, system-ui, sans-serif',
      h4: { fontWeight: 700, letterSpacing: -0.5 }, h5: { fontWeight: 700 }, h6: { fontWeight: 600 },
      button: { textTransform: 'none', fontWeight: 600 },
    },
    components: {
      MuiCssBaseline: {
        styleOverrides: {
          html: { WebkitTextSizeAdjust: '100%' },
          body: { overflowX: 'hidden' },
          // el contenido de cada pantalla puede encogerse: las tablas y listas largas se desplazan DENTRO de su caja
          'main > div': { minWidth: 0 },
          'main > div.MuiBox-root': { gridTemplateColumns: 'minmax(0, 1fr)' },
          // 16 px en los campos evita que el celular haga zoom automático al tocarlos
          '@media (max-width:599px)': { 'input, select, textarea': { fontSize: '16px !important' } },
        },
      },
      MuiPaper: { styleOverrides: { root: { backgroundImage: 'none' } } },
      MuiTableCell: { styleOverrides: { head: { fontWeight: 700, background: dark ? '#1b2a3a' : '#f6f8fa', whiteSpace: 'nowrap' } } },
    },
  })
}
