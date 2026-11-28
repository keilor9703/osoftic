# OSOFTIC — Gestión y control del personal de OFTIC

Plataforma web sobre el Excel institucional: calcula el **parte** (fuerza efectiva, disponible, novedades y otros criterios), permite consultar/editar personal y novedades, y exporta el Excel actualizado sin alterar su estructura.

```
backend/   FastAPI + pandas/openpyxl + JWT      (API REST en :8000)
frontend/  React + TypeScript + MUI + ECharts   (UI en :5173)
data/      OFTIC.xlsx, respaldos y auditoría    (NO se versiona: datos personales)
docs/      Análisis del Excel y reglas de cálculo
```

## Puesta en marcha
```bash
# 1. Datos: copiar el Excel real
cp /ruta/SEPTIEMBRE.xlsx data/OFTIC.xlsx

# 2. Backend
cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
export OSOFTIC_JWT_SECRET="$(python3 -c 'import secrets;print(secrets.token_hex(32))')"
uvicorn app.main:app --port 8000

# 3. Frontend (otra terminal)
cd frontend && npm install && npm run dev      # http://localhost:5173
```
Usuarios de demostración: `oficial/oficial2026`, `admin/osoftic2026`, `consulta/consulta2026` (cambiables con `OSOFTIC_*_PASSWORD`). Documentación interactiva de la API: `http://localhost:8000/docs`.

Pruebas: `cd backend && pip install -r requirements-dev.txt && python -m pytest -q`.

**Publicación (Render + Vercel, con carga manual del Excel):** ver `docs/DEPLOY.md`.

## Garantías sobre el Excel
Solo se escriben las celdas modificadas; nunca se agregan, quitan ni renombran columnas u hojas. Cada escritura: bloqueo de archivo → verificación de versión de la fila (409 si otro la cambió, incluso editando el Excel a mano) → respaldo en `data/backups/` → archivo temporal → **verificación de integridad** (hojas, encabezados, nº de filas, valores) → reemplazo atómico. Toda modificación queda en auditoría (`data/audit.db`).

## Configuración
Reglas de grados, novedades y partes: `backend/config/reglas.yaml` (ver `docs/REGLAS_Y_ANALISIS_EXCEL.md`).
Variables: `OSOFTIC_EXCEL_PATH`, `OSOFTIC_DATA_DIR`, `OSOFTIC_JWT_SECRET`, `OSOFTIC_JWT_MINUTES`.

## Roles (preparados)
`admin`, `oficial_semana`, `consulta`; permisos `leer/editar/novedades/exportar/auditoria` ya verificados en cada endpoint (`backend/app/core/security.py`).

## Reglas de novedades y formaciones
- **Reglas de novedades** (menú *Reglas de novedades*): cada texto de la columna NOVEDAD tiene un efecto —*excluye de la fuerza disponible*, *novedad pero sigue disponible* o *no cuenta como novedad*—. Se cambia desde la app, con **simulador de impacto** antes de aplicar y panel de **verificación del parte**. Los ajustes quedan en `data/reglas_novedades.json` y en auditoría; el Excel no se toca.
- **Formaciones** (menú *Formaciones*): pase de lista en vivo. Se define quién debe llegar (turno, grupo, categoría, grado…, evaluando las novedades en la fecha de la actividad), se marca con un toque quién llegó y el sistema muestra el parte esperado, el presente y el que falta. Quien tiene novedad aparece aparte y también se puede marcar si llega; cualquier otra persona se puede agregar. Se guardan en `data/formaciones.db` y se exportan a Excel.

## Gestión del personal
Desde *Personal*: **Agregar funcionario** (fila nueva al final del Excel con el formato de la anterior; las columnas no cambian), **Desactivar / Reactivar** (lo excluye de partes, listados y formaciones sin tocar el Excel; reversible; se guarda en `personal_inactivos.json`) y **Eliminar** (borra la fila del Excel y renumera; solo `admin`, con confirmación por cédula, respaldo previo y detalle en auditoría).

## Formaciones: partes por tipo y parte aparte
Cada formación muestra el parte (cinco cifras) de **cada tipo de novedad** —pulsándolo se ve quiénes lo componen—, el parte de **quienes llegaron sin estar previstos** y, en un parte separado, los tipos marcados como **«parte aparte»** (por defecto, comisión): no se mezclan con las novedades, no se esperan ni cuentan como faltantes, y si llegan se marcan. En *Reglas de novedades → Por tipo* se configura, para cada tipo, si excluye de los disponibles y si va en parte aparte.
