import { Navigate, Route, Routes } from 'react-router-dom'
import { RequireAuth } from './auth'
import Layout from './components/Layout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Personal from './pages/Personal'
import Novedades from './pages/Novedades'
import Partes from './pages/Partes'
import Auditoria from './pages/Auditoria'
import Archivo from './pages/Archivo'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/personal" element={<Personal />} />
        <Route path="/novedades" element={<Novedades />} />
        <Route path="/partes" element={<Partes />} />
        <Route path="/auditoria" element={<Auditoria />} />
        <Route path="/archivo" element={<Archivo />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
