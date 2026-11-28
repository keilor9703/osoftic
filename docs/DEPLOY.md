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

## 4. Respaldo permanente (para no volver a subir el Excel)
El disco de Render gratis se borra al reiniciar o dormirse. Para que **el Excel, la auditoría, las formaciones y las reglas sobrevivan**, el backend los guarda en un **repositorio privado de GitHub** y los recupera solo al arrancar:

1. En GitHub cree un repositorio **PRIVADO** nuevo, p. ej. `osoftic-datos`, marcando **Add a README** (no debe estar vacío). **Nunca** use un repositorio público: contiene cédulas y celulares. Si es público, OSOFTIC se niega a guardar.
2. GitHub → Settings → Developer settings → **Personal access tokens → Fine-grained tokens → Generate new token**: *Repository access* = **Only select repositories → osoftic-datos**; *Permissions → Contents = Read and write*. Copie el token.
3. En Render → servicio → **Environment**, agregue:

| Variable | Valor |
|---|---|
| `OSOFTIC_GITHUB_TOKEN` | el token del paso 2 |
| `OSOFTIC_GITHUB_REPO` | `su-usuario/osoftic-datos` |
| `OSOFTIC_GITHUB_BRANCH` | opcional, por defecto `main` |

4. Guarde y redespliegue. En **Archivo Excel** debe aparecer *«Respaldo permanente activo»*. Suba el Excel **una sola vez**: desde ese momento, cada cambio se sube en ≤ 10 s y, tras cualquier reinicio, se restaura solo (verá *«Al arrancar se recuperó: OFTIC.xlsx…»*).
5. El historial de commits del repositorio de datos es además un **respaldo versionado** del Excel.

Qué se guarda (carpeta `datos/` del repositorio): `OFTIC.xlsx`, `OFTIC.meta.json`, `reglas_novedades.json`, `audit.db`, `formaciones.db`.
Limitaciones: si GitHub no responde, la app sigue funcionando y reintenta (el estado se ve en *Archivo Excel*); lo no subido aún se perdería solo si Render se reinicia en esos segundos.

## ⚠️ Persistencia sin respaldo (solo si NO configura el paso 4)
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
