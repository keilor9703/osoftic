import { useEffect, useState } from 'react'
import { Box, Paper, Table, TableBody, TableCell, TableContainer, TableHead, TablePagination, TableRow, Typography } from '@mui/material'
import { api, errMsg } from '../api'
import { ErrorBox } from '../components/ui'
import { C } from '../theme'

interface Row { id: number; ts: string; usuario: string; accion: string; funcionario: string; campo: string; valor_anterior: string | null; valor_nuevo: string | null }

export default function Auditoria() {
  const [rows, setRows] = useState<Row[]>([]); const [total, setTotal] = useState(0); const [page, setPage] = useState(0); const [size, setSize] = useState(25); const [err, setErr] = useState('')
  useEffect(() => { api.get('/auditoria', { params: { page: page + 1, size } }).then((r) => { setRows(r.data.items); setTotal(r.data.total) }).catch((e) => setErr(errMsg(e))) }, [page, size])
  const v = (x: string | null) => (x == null ? <i style={{ opacity: 0.5 }}>vacío</i> : x)
  return (
    <Box sx={{ display: 'grid', gap: 2 }}>
      <ErrorBox msg={err} />
      <Paper variant="outlined" sx={{ borderColor: 'divider' }}>
        <Box sx={{ px: 2, pt: 1.5 }}><Typography sx={{ fontWeight: 600 }}>{total} cambios registrados</Typography></Box>
        <TableContainer sx={{ maxHeight: '68vh' }}>
          <Table size="small" stickyHeader>
            <TableHead><TableRow><TableCell>Fecha y hora</TableCell><TableCell>Usuario</TableCell><TableCell>Acción</TableCell><TableCell>Funcionario</TableCell><TableCell>Campo</TableCell><TableCell>Valor anterior</TableCell><TableCell>Valor nuevo</TableCell></TableRow></TableHead>
            <TableBody>
              {rows.map((r) => (
                <TableRow key={r.id} hover>
                  <TableCell>{new Date(r.ts).toLocaleString('es-CO')}</TableCell><TableCell>{r.usuario}</TableCell><TableCell>{r.accion.replace(/_/g, ' ')}</TableCell>
                  <TableCell>{r.funcionario}</TableCell><TableCell>{r.campo}</TableCell><TableCell>{v(r.valor_anterior)}</TableCell><TableCell>{v(r.valor_nuevo)}</TableCell>
                </TableRow>
              ))}
              {!rows.length && <TableRow><TableCell colSpan={7} align="center" sx={{ py: 6, color: 'text.secondary' }}>Aún no hay modificaciones registradas</TableCell></TableRow>}
            </TableBody>
          </Table>
        </TableContainer>
        <TablePagination component="div" count={total} page={page} rowsPerPage={size} rowsPerPageOptions={[25, 50, 100]} onPageChange={(_, p) => setPage(p)} onRowsPerPageChange={(e) => { setSize(+e.target.value); setPage(0) }} labelRowsPerPage="Filas" />
      </Paper>
    </Box>
  )
}
