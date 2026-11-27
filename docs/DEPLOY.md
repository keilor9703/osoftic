# Despliegue: backend en Render + frontend en Vercel

Arquitectura: `Navegador → Vercel (React) → HTTPS → Render (FastAPI) → Excel cargado manualmente`.
El Excel **no está en el repositorio**: se sube desde la pantalla **Archivo Excel**.

## 0. Antes de empezar
- Suba la rama a la que despliegue (`claude/kind-galileo-eh612j` o `main` tras fusionarla). Render y Vercel despliegan la rama que elija.
- Datos personales (cédulas, celulares, correos) quedarán en servidores de terceros: confirme que la institución lo autoriza.

## 1. Backend en Render
1. https://dashboard.render.com → **New + → Blueprint** → conecte el repositorio `keilor9703/osoftic` y elija la rama. Render lee `render.yaml`.
2. Cuando pida las variables marcadas `sync: false`, escriba:

| Variable | Valor |
|---|---|
| `OSOFTIC_ADMIN_PASSWORD` | clave de **admin**, ≥ 10 caracteres (obligatoria) |
| `OSOFTIC_OFICIAL_PASSWORD` | clave de **oficial** (opcional; sin ella ese usuario no existe) |
| `OSOFTIC_CONSULTA_PASSWORD` | clave de **consulta** (opcional) |
| `OSOFTIC_CORS_ORIGINS` | URL de Vercel (paso 2). Déjela vacía ahora y complétela después |

   `OSOFTIC_JWT_SECRET` se genera solo. En producción **no existen** los usuarios de demostración ni `/docs`.
3. Cuando termine, anote la URL: `https://osoftic-api.onrender.com`. Compruebe `https://…onrender.com/api/health` → `{"status":"ok"}`.

## 2. Frontend en Vercel
1. https://vercel.com/new → importe el mismo repositorio.
2. **Root Directory: `frontend`**. El preset es Vite (ya hay `vercel.json`).
3. **Environment Variables**: `VITE_API_URL` = URL de Render del paso 1 (sin `/` final).
4. Deploy. Anote la URL (`https://osoftic.vercel.app`).
5. Vuelva a Render → servicio → **Environment** → `OSOFTIC_CORS_ORIGINS` = esa URL → guarde (se reinicia solo).

## 3. Primer uso
1. Abra la URL de Vercel e ingrese como `admin` (o `oficial`).
2. Como aún no hay Excel, lo lleva a **Archivo Excel**: elija el `.xlsx` y pulse **Validar y cargar**. Se valida hoja y columnas antes de aceptar.
3. Listo: panel, personal, novedades y partes ya calculan sobre ese archivo.
4. **Descargue el Excel actualizado** (misma pantalla) al terminar cada jornada de cambios.

## ⚠️ Persistencia (importante)
En el plan **free** de Render el disco es **efímero**: se borra al reiniciar, redesplegar o cuando el servicio se duerme tras ~15 min sin uso. Se pierde el Excel cargado, los respaldos, la auditoría, **las formaciones y las reglas de novedades ajustadas desde la app**; la app lo detecta y vuelve a pedir la carga.
- **Uso de prueba**: sirve; descargue el Excel con frecuencia y vuelva a subirlo tras cada reinicio. El primer acceso tras dormirse tarda ~1 min.
- **Uso real**: plan **Starter** (~US$7/mes) + disco persistente: en `render.yaml` descomente `disk:` y `plan: starter`, y ponga `OSOFTIC_DATA_DIR=/var/data`. Así Excel, respaldos y auditoría sobreviven.

## Variables de referencia
| Variable | Dónde | Descripción |
|---|---|---|
| `OSOFTIC_ENV=production` | Render | exige secretos, desactiva demo y `/docs` |
| `OSOFTIC_JWT_SECRET` | Render | ≥ 32 caracteres |
| `OSOFTIC_*_PASSWORD` | Render | claves de los usuarios (≥ 10 caracteres) |
| `OSOFTIC_CORS_ORIGINS` | Render | orígenes permitidos, separados por coma |
| `OSOFTIC_DATA_DIR` | Render | carpeta de Excel, respaldos y auditoría |
| `VITE_API_URL` | Vercel | URL pública del backend |

Tras 5 intentos fallidos de login desde la misma IP y usuario, se bloquea 10 minutos.
