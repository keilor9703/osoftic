import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Alert, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, Paper, Typography } from '@mui/material'
import UploadFileIcon from '@mui/icons-material/UploadFileOutlined'
import DownloadIcon from '@mui/icons-material/FileDownloadOutlined'
import { api, download, errMsg } from '../api'
import { useAuth } from '../auth'
import { ErrorBox } from '../components/ui'
import { C } from '../theme'

interface Estado {
  cargado: boolean; hoja: string; registros?: number; columnas?: number; modificado?: string
  nombre_original?: string; cargado_por?: string; cargado_en?: string; avisos?: string[]
  respaldo?: { activa: boolean; ultima_sincronizacion: string | null; error: string | null; restaurados: string[]; repositorio?: string | null; rama?: string | null }
}

export default function Archivo() {
  const { can } = useAuth()
  const nav = useNavigate()
  const input = useRef<HTMLInputElement>(null)
  const [est, setEst] = useState<Estado | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [ok, setOk] = useState<Estado | null>(null)
  const puede = can('archivo')

  const cargarEstado = () => api.get('/archivo/estado').then((r) => setEst(r.data)).catch((e) => setErr(errMsg(e)))
  useEffect(() => { cargarEstado() }, [])

  const subir = async () => {
    if (!file) return
    setBusy(true); setErr(''); setOk(null); setConfirm(false)
    const fd = new FormData(); fd.append('file', file)
    try {
      const r = await api.post('/archivo', fd)
      setOk(r.data); setEst(r.data); setFile(null); if (input.current) input.current.value = ''
    } catch (e) { setErr(errMsg(e)) } finally { setBusy(false) }
  }
  const fmt = (s?: string) => (s ? new Date(s).toLocaleString('es-CO') : '—')

  if (!est) return <Box sx={{ display: 'grid', placeItems: 'center', height: 300 }}><CircularProgress /></Box>
  return (
    <Box sx={{ display: 'grid', gap: 2.5, maxWidth: 820 }}>
      <ErrorBox msg={err} />
      {!est.cargado && (
        <Alert severity="warning">
          {puede ? 'Aún no hay un Excel cargado. Suba el archivo del personal para comenzar.' : 'Aún no hay un Excel cargado. Solicite a un administrador u Oficial de Semana que lo suba.'}
        </Alert>
      )}
      {est.respaldo && (() => {
        const r = est.respaldo!
        const donde = r.repositorio ? ` Repositorio: ${r.repositorio}${r.rama ? ` · rama ${r.rama}` : ''}.` : ''
        if (!r.activa) return (
          <Alert severity="error" variant="outlined">
            <b>Sin respaldo permanente: los datos se perderán si Render se reinicia.</b>{' '}
            {r.error ?? 'No está configurado el repositorio de datos (OSOFTIC_GITHUB_TOKEN y OSOFTIC_GITHUB_REPO). Ver docs/DEPLOY.md, sección 4.'}{donde}
          </Alert>)
        if (r.error) return (
          <Alert severity="warning" variant="outlined">
            <b>Respaldo con problemas (se reintenta cada pocos segundos).</b> {r.error}{donde}
          </Alert>)
        return (
          <Alert severity="success" variant="outlined">
            <b>Respaldo permanente activo.</b> Excel, formaciones, reglas y auditoría se guardan en un repositorio privado y se recuperan solos si Render se reinicia.{donde}
            {r.ultima_sincronizacion ? ` Última sincronización: ${fmt(r.ultima_sincronizacion)}.` : ' Esperando la primera sincronización…'}
            {r.restaurados.length > 0 && ` Al arrancar se recuperó: ${r.restaurados.join(', ')}.`}
          </Alert>)
      })()}
      {est.cargado && (
        <Paper variant="outlined" sx={{ p: 2.5, borderColor: 'divider' }}>
          <Typography sx={{ fontWeight: 700, color: 'primary.main', mb: 1 }}>Archivo de trabajo actual</Typography>
          <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', mb: 1.5 }}>
            <Chip label={`${est.registros} funcionarios`} color="primary" />
            <Chip label={`Hoja: ${est.hoja}`} variant="outlined" />
            <Chip label={`${est.columnas} columnas`} variant="outlined" />
          </Box>
          <Typography sx={{ fontSize: 14 }}>Origen: <b>{est.nombre_original ?? 'archivo inicial'}</b>{est.cargado_por ? ` · cargado por ${est.cargado_por}` : ''}</Typography>
          <Typography color="text.secondary" sx={{ fontSize: 13 }}>Cargado: {fmt(est.cargado_en)} · Última modificación: {fmt(est.modificado)}</Typography>
          {can('exportar') && <Button sx={{ mt: 2 }} variant="outlined" startIcon={<DownloadIcon />} onClick={() => download('/export/excel', {}, 'OFTIC.xlsx').catch((e) => setErr(errMsg(e)))}>Descargar Excel actualizado</Button>}
        </Paper>
      )}

      {puede && (
        <Paper variant="outlined" sx={{ p: 2.5, borderColor: 'divider' }}>
          <Typography sx={{ fontWeight: 700, color: 'primary.main', mb: 1 }}>{est.cargado ? 'Reemplazar el Excel' : 'Subir el Excel'}</Typography>
          <Box onClick={() => input.current?.click()} sx={{ border: '2px dashed', borderColor: file ? C.green : 'divider', borderRadius: 2, p: 4, textAlign: 'center', cursor: 'pointer', '&:hover': { bgcolor: 'action.hover' } }}>
            <UploadFileIcon sx={{ fontSize: 40, color: file ? C.green : 'text.secondary' }} />
            <Typography sx={{ fontWeight: 600 }}>{file ? file.name : 'Haga clic para elegir el archivo .xlsx'}</Typography>
            <Typography color="text.secondary" sx={{ fontSize: 12.5 }}>{file ? `${(file.size / 1024).toFixed(0)} KB` : `Debe contener la hoja «${est.hoja}» con las columnas originales. Máximo 15 MB.`}</Typography>
            <input ref={input} type="file" accept=".xlsx" hidden onChange={(e) => { setFile(e.target.files?.[0] ?? null); setOk(null); setErr('') }} />
          </Box>
          <Box sx={{ display: 'flex', gap: 1, mt: 2, alignItems: 'center' }}>
            <Button variant="contained" color="secondary" disabled={!file || busy} onClick={() => (est.cargado ? setConfirm(true) : subir())}>
              {busy ? <CircularProgress size={20} color="inherit" /> : 'Validar y cargar'}
            </Button>
            {file && <Button onClick={() => { setFile(null); if (input.current) input.current.value = '' }}>Quitar</Button>}
          </Box>
          <Alert severity="info" variant="outlined" sx={{ mt: 2, fontSize: 13 }}>
            El archivo se valida antes de cargarlo (hoja, columnas, funcionarios). Si el actual existe, se conserva un respaldo. Descargue el Excel actualizado con regularidad: en servicios gratuitos el almacenamiento se reinicia.
          </Alert>
        </Paper>
      )}

      {ok && (
        <Alert severity={ok.avisos?.length ? 'warning' : 'success'} action={<Button size="small" onClick={() => nav('/')}>Ir al panel</Button>}>
          Archivo cargado: <b>{ok.registros}</b> funcionarios.
          {ok.avisos?.map((a) => <div key={a}>• {a}</div>)}
        </Alert>
      )}

      <Dialog open={confirm} onClose={() => setConfirm(false)}>
        <DialogTitle>Reemplazar el Excel actual</DialogTitle>
        <DialogContent>
          <Typography>Se reemplazarán los datos actuales por <b>{file?.name}</b>. Los cambios hechos en OSOFTIC que no estén en ese archivo se perderán de la vista (queda un respaldo del actual y el registro en auditoría).</Typography>
        </DialogContent>
        <DialogActions sx={{ p: 2 }}><Button onClick={() => setConfirm(false)}>Cancelar</Button><Button variant="contained" color="warning" onClick={subir}>Reemplazar</Button></DialogActions>
      </Dialog>
    </Box>
  )
}
