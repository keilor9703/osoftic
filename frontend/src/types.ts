export interface Novedad {
  texto: string | null; tipo: string | null; efecto: string | null
  estado: 'vigente' | 'por_vencer' | 'vencida' | 'programada' | null
  con_hora?: boolean
  inicio: string | null; dias: number | null; fin: string | null; ultimo_dia: string | null; dias_restantes: number | null; dias_para_inicio: number | null; vigente: boolean
}
export interface Funcionario {
  id: string; _row: number; version: string
  datos: Record<string, string | number | null>
  categoria: string | null; novedad: Novedad; con_novedad: boolean; disponible: boolean
  activo?: boolean; baja?: { motivo: string; desde: string; por: string } | null
}
export interface Categoria { id: string; nombre: string; cantidad: number }
export interface Parte { texto: string; valores: number[]; categorias: Categoria[]; total: number; sin_clasificar: number }
export interface Brief { id: string; nombre: string; grado: string; novedad: string; fin: string | null; dias_restantes: number | null }
export interface Dashboard {
  fecha_corte: string; hora_corte?: string
  kpis: { fuerza_efectiva: number; fuerza_disponible: number; con_novedad: number; fuera_de_disponibilidad: number; porcentaje_disponibilidad: number; categorias: Categoria[] }
  partes: { efectiva: Parte; disponible: Parte; novedades: Parte }
  graficos: {
    por_categoria: Categoria[]
    por_grado: { nombre: string; cantidad: number; categoria: string | null }[]
    por_grupo: { nombre: string; disponibles: number; novedades: number }[]
    por_turno: { nombre: string; disponibles: number; novedades: number }[]
    disponibles_vs_novedades: { nombre: string; cantidad: number }[]
    novedades_por_tipo: { nombre: string; id: string; color: string; cantidad: number }[]
    novedades_detalle: { nombre: string; cantidad: number }[]
    evolucion_novedades: { fecha: string; cambios: number }[]
    evolucion_suficiente: boolean
  }
  alertas: Record<string, { total: number; items: Brief[] }>
  filtros: { activos: Record<string, unknown>; total_sin_filtrar: number; total_filtrado: number }
}
export interface Facetas {
  grado: { valor: string; cantidad: number }[]; grupo: { valor: string; cantidad: number }[]
  aptitud: { valor: string; cantidad: number }[]; turno: { valor: string; cantidad: number }[]
  novedad: { valor: string; cantidad: number }[]
  novedad_tipo: { valor: string; nombre: string }[]; categoria: { valor: string; nombre: string }[]
  columnas: string[]
}
export interface User { username: string; name: string; role: string; permisos: string[] }
