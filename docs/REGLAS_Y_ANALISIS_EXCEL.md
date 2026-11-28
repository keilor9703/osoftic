# Análisis del Excel y reglas de cálculo (Fase 2)

Fuente: hoja **`OFTIC 2026`** (las hojas `Hoja1`, `oficiales PDI`, `Hoja2` están ocultas y **se ignoran**, por decisión del cliente).

## Estructura real (22 columnas, encabezado en fila 1, 204 funcionarios)
`No.`, `GR`, `APELLIDOS Y NOMBRES`, `CÉDULA`, `PLACA`, `CELULAR`, `CORREO_ELECTRONICO`, `GRUPO`, `DEPENDENCIA`, `CARGO`, `NACIMIENTO`, `MES NACIMIENTO`, `RH`, `ESTADO CIVIL`, `GENERO`, `APTITUD`, `T. DESCANSO`, `NOVEDAD`, `INICIO NOVEDAD`, `DIAS NOVEDAD`, `PRESENTACIÓN`, `BRIGADISTA`.

Particularidades detectadas y cómo se tratan:
| Hallazgo | Tratamiento |
|---|---|
| Celdas con un espacio `" "` (novedad, brigadista…) | Se normalizan a vacío: **no son novedad** |
| Espacios finales (`"A "`, `"B "`) | Comparaciones normalizadas (sin tildes, mayúsculas, trim) |
| `PRESENTACIÓN` = `INICIO NOVEDAD` + `DIAS NOVEDAD` en el 100 % de las filas con datos | Es la fecha de fin; si falta se calcula |
| Celda suelta fuera de la tabla (col. W) y filas vacías con formato hasta la 405 | Ignoradas; no se escriben |
| Grados con año (`ADS17`, `PRO04`, `TEA21`…) | Personal no uniformado (confirmado) |
| Novedades sin fechas (`RESPONSABLE TIC …`, `COMISION … A GUSOF`) | Vigentes hasta que el usuario las finalice |
| Novedades con fecha de 2025 o ya cumplida | Estado **vencida** (alerta; no excluyen) |

## El parte
Cinco cifras: **Oficiales – Nivel Ejecutivo – Patrulleros (PT) – Patrulleros de Policía (PP) – No uniformados**.
Grados por categoría (configurables en `backend/config/reglas.yaml`; el sistema **rechaza** un grado en dos categorías):
Oficiales `GR CR TC MY CT TE ST` · Nivel Ejecutivo `CM IJ IT SI` · `PT` · `PP` · civiles por patrón `^(ASE|PRO|TEA|TES|ADS|APA)\d{2}$`.
Un grado no reconocido **no se cuenta** en las cinco cifras y se reporta como alerta.

Resultado real (204 funcionarios): **fuerza efectiva 30-129-27-6-12**, verificada contra un conteo independiente con pandas.

## Fuerza disponible / novedades
- **Efectiva**: todos los registros con nombre/grado.
- **Disponible**: efectiva − quienes tienen una novedad *vigente* cuyo efecto es `excluye` (o aptitud excluyente, hoy ninguna).
- **Novedades**: quienes tienen novedad vigente.
- Vigente = hay texto y (no hay fecha de fin **o** fin ≥ fecha de corte). La fecha de corte es hoy, ajustable en la barra superior.
- Efecto por novedad (reglas ordenadas por regex, editables) — **supuestos a validar**:

| Novedad | Tipo | Efecto |
|---|---|---|
| VACACIONES, ESTADO DE GESTACIÓN – VACACIONES | Vacaciones | excluye |
| INCAPACIDAD * | Incapacidad | excluye |
| CURSO ASCENSO | Capacitación | excluye |
| PERMISO POR … | Permiso | excluye |
| COMISION EN … / COMISION PLATEADO | Comisión | excluye |
| COMISION `<unidad>` A GUSOF (personal de otra unidad comisionado a OFTIC) | Administrativa | **no excluye** |
| RESPONSABLE TIC `<unidad>` | Administrativa | **no excluye** |
| ESTADO DE GESTACIÓN – TRABAJO EN CASA | Administrativa | **no excluye** |
| Cualquier texto no reconocido | Sin clasificar | excluye (prudente) + alerta |

## Partes dinámicos
Se definen en `reglas.yaml` (`partes:`) con filtros declarativos (`disponible`, `con_novedad`, `tipos`) o un `parametro` (grupo, turno, aptitud…). Agregar uno no requiere código.


## Fechas de las novedades (regla exacta)
La novedad cubre el intervalo **[INICIO, PRESENTACIÓN)**: desde el día de inicio hasta el día **anterior** a la presentación.
`PRESENTACIÓN = INICIO + DIAS` es el día en que el funcionario **regresa**: ese día ya figura disponible.

| Fecha de corte | Estado | ¿Excluye / cuenta como novedad? |
|---|---|---|
| antes de INICIO | **Programada** | No |
| INICIO … día anterior a PRESENTACIÓN (último día) | Vigente / Termina pronto (≤ 7 días) | Sí |
| PRESENTACIÓN o después | **Vencida** (terminó) | No |
| sin fecha de fin | Vigente hasta que alguien la finalice | Sí |

Ejemplo del Excel: vacaciones desde 26/09, 30 días → último día 25/10, se presenta 26/10 (ese día ya está disponible).
Si en su institución la fecha de presentación aún cuenta como día de novedad, cambie `presentacion_es_dia_disponible: false` en `reglas.yaml`.
La "fecha de hoy" se calcula en hora de Colombia (`OSOFTIC_TZ`, por defecto `America/Bogota`), no en la del servidor; en pantalla, la fecha de corte avisa en naranja cuando no es hoy y se renueva sola a medianoche.

## Formaciones en vivo
La lista de una formación no se congela al crearla: se recalcula en cada consulta con el personal y las novedades vigentes **en la fecha de la formación**. Solo se guardan el criterio, las marcas de llegada y las personas agregadas a mano. Al **cerrar**, el resultado queda fijo; al reabrir, vuelve a calcularse. Las novedades de asistencia (llegada tarde, no llegó, inasistencia) están configuradas como *novedad que no excluye*: se registran pero la persona sigue siendo esperada.


## Novedades con hora (permisos por horas)
`INICIO NOVEDAD` y `PRESENTACIÓN` pueden llevar hora **en la misma celda** (el Excel ya admite fecha y hora; no se agregan columnas; el formato pasa a `dd/mm/aaaa hh:mm`).
La novedad rige en el intervalo **[inicio, fin)** evaluado en un **instante** (fecha + hora):

| Caso | Registro | Resultado |
|---|---|---|
| Permiso por horas | inicio hoy 07:00, fin hoy 17:00 | 06:59 disponible · 07:00–16:59 **no disponible** · 17:00 disponible |
| Todo un día | inicio = fin = hoy (sin horas) | hoy no disponible; mañana disponible (se presenta mañana) |
| Varios días sin horas | 26/09 + 30 días | último día 25/10; el 26/10 ya disponible (a cualquier hora) |

- El instante de consulta es la **fecha de corte + hora de corte** de la barra superior. Si la hora queda vacía: hoy = la hora actual de Colombia (el panel se refresca cada minuto); otra fecha = inicio de ese día.
- Cada **formación** tiene fecha y hora: la lista se evalúa a ese momento (una formación a las 10:00 no espera a quien tiene permiso de 07:00 a 17:00; a las 18:00 sí). Se puede cambiar su fecha y hora y se recalcula.
- Las novedades de día completo dan el mismo resultado a cualquier hora del día.
