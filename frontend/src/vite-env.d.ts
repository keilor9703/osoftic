/// <reference types="vite/client" />
interface ImportMetaEnv {
  /** URL del backend (p. ej. https://osoftic-api.onrender.com). Vacío = mismo origen (proxy de desarrollo). */
  readonly VITE_API_URL?: string
  /** '1' muestra los usuarios de demostración en el login (solo desarrollo). */
  readonly VITE_SHOW_DEMO?: string
}
