from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, model_validator

from ..core.config import Settings
from ..core.security import ROLE_PERMISSIONS, authenticate, create_token, login_bloqueado, login_fallido, login_ok
from ..services import archivo, dashboard as dash, export as exp, filtros as flt, formaciones as fm, novedades as nov, partes, personal, reglas_novedades as rn
from ..services.context import Context
from .deps import current_user, fecha_corte, get_ctx, require_permission

router = APIRouter(prefix="/api")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ----------------------------------------------------------------- auth
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


@router.post("/auth/login", tags=["auth"])
def login(body: LoginIn, request: Request, ctx: Context = Depends(get_ctx)):
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "?"))
    key = f"{ip}|{body.username.strip().lower()}"
    if login_bloqueado(key):
        raise HTTPException(429, "Demasiados intentos fallidos. Espere 10 minutos e intente de nuevo.")
    u = authenticate(body.username, body.password)
    if not u:
        login_fallido(key)
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    login_ok(key)
    return {"access_token": create_token(u, ctx.settings), "token_type": "bearer",
            "user": {"username": u["username"], "name": u["nombre"], "role": u["role"],
                     "permisos": sorted(ROLE_PERMISSIONS[u["role"]])}}


@router.get("/auth/me", tags=["auth"])
def me(user=Depends(current_user)):
    return {**user, "permisos": sorted(ROLE_PERMISSIONS.get(user["role"], []))}


@router.api_route("/health", methods=["GET", "HEAD"], tags=["meta"])
def health():
    return {"status": "ok"}


def filtros_dep(q: str | None = None, grado: str | None = None, categoria: str | None = None,
                grupo: str | None = None, aptitud: str | None = None, turno: str | None = None,
                novedad: str | None = None, novedad_tipo: str | None = None, estado_novedad: str | None = None,
                disponible: str | None = None) -> flt.Filtros:
    """Filtros combinables (valores múltiples separados por '|')."""
    return flt.construir(q, grado, categoria, grupo, aptitud, turno, novedad, novedad_tipo, estado_novedad, disponible)


# ------------------------------------------------------- archivo Excel
@router.get("/archivo/estado", tags=["archivo"])
def archivo_estado(ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return archivo.estado(ctx)


@router.post("/archivo", tags=["archivo"])
async def archivo_subir(file: UploadFile = File(...), ctx: Context = Depends(get_ctx),
                        user=Depends(require_permission("archivo"))):
    """Carga manual del Excel de trabajo (reemplaza el actual; se conserva un respaldo)."""
    limite = ctx.settings.max_upload_mb * 1024 * 1024
    data = await file.read(limite + 1)
    return archivo.cargar(ctx, file.filename or "archivo.xlsx", data, user["username"])


# ------------------------------------------------------------ dashboard
@router.get("/dashboard", tags=["dashboard"])
def dashboard(hoy: datetime = Depends(fecha_corte), f: flt.Filtros = Depends(filtros_dep),
              ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    todos = ctx.registros(hoy)
    sel = flt.aplicar(todos, f, ctx.reglas)
    res = dash.construir(ctx, sel, hoy)
    res["filtros"] = {"activos": f.activos(), "total_sin_filtrar": len(todos), "total_filtrado": len(sel)}
    return res


# ------------------------------------------------------------- personal
@router.get("/personal", tags=["personal"])
def personal_list(f: flt.Filtros = Depends(filtros_dep), inactivos: str = Query("no", pattern="^(no|solo|todos)$"), sort: str | None = None,
                  order: str = Query("asc", pattern="^(asc|desc)$"),
                  page: int = Query(1, ge=1), size: int = Query(25, ge=1, le=500),
                  hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    sel = flt.aplicar(ctx.registros(hoy, inactivos=inactivos), f, ctx.reglas)
    return personal.listar(ctx, sel, sort=sort, order=order, page=page, size=size)


@router.get("/personal/facetas", tags=["personal"])
def personal_facetas(hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return personal.facetas(ctx, ctx.registros(hoy))


@router.get("/personal/{id_}", tags=["personal"])
def personal_get(id_: str, hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return ctx.obtener(id_, hoy)


class AltaIn(BaseModel):
    datos: dict[str, Any]


class BajaIn(BaseModel):
    motivo: str = Field(min_length=1, max_length=200)


@router.post("/personal", tags=["personal"])
def personal_crear(body: AltaIn, hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(require_permission("personal"))):
    """Agrega un funcionario al Excel (acción explícita; no cambia las columnas)."""
    return personal.crear(ctx, body.datos, user["username"], hoy)


@router.post("/personal/{id_}/desactivar", tags=["personal"])
def personal_desactivar(id_: str, body: BajaIn, hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(require_permission("personal"))):
    return personal.desactivar(ctx, id_, body.motivo, user["username"], hoy)


@router.post("/personal/{id_}/reactivar", tags=["personal"])
def personal_reactivar(id_: str, hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(require_permission("personal"))):
    return personal.reactivar(ctx, id_, user["username"], hoy)


@router.delete("/personal/{id_}", tags=["personal"])
def personal_eliminar(id_: str, version: str | None = None, ctx: Context = Depends(get_ctx), user=Depends(require_permission("eliminar_personal"))):
    """Elimina definitivamente la fila del Excel. Solo administradores."""
    return personal.eliminar(ctx, id_, version, user["username"])


class EditIn(BaseModel):
    version: str | None = Field(None, description="versión leída; si cambió -> 409")
    cambios: dict[str, Any]


@router.patch("/personal/{id_}", tags=["personal"])
def personal_patch(id_: str, body: EditIn, hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(require_permission("editar"))):
    return personal.actualizar(ctx, id_, body.version, body.cambios, user["username"], hoy=hoy)


# ------------------------------------------------------------ novedades
class NovedadIn(BaseModel):
    version: str | None = None
    texto: str = Field(min_length=1, max_length=200)
    inicio: str | None = None
    dias: int | None = Field(None, ge=0, le=3660)
    fin: str | None = None


@router.get("/novedades", tags=["novedades"])
def novedades_list(tipo: str | None = None, estado: str | None = Query(None, description="activas|vigente|por_vencer|vencida"),
                   q: str | None = None, sort: str = "jerarquia", order: str = "asc", hoy: datetime = Depends(fecha_corte),
                   f: flt.Filtros = Depends(filtros_dep), ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    f.q = None  # aquí 'q' busca por nombre o texto de novedad (lo resuelve nov.listar)
    f.valores.pop("novedad_tipo", None); f.valores.pop("estado_novedad", None)  # los gestionan 'tipo' y 'estado'
    sel = flt.aplicar(ctx.registros(hoy), f, ctx.reglas)
    return nov.listar(ctx, sel, tipo=tipo, estado=estado, q=q, sort=sort, order=order)


@router.put("/novedades/{id_}", tags=["novedades"])
def novedad_guardar(id_: str, body: NovedadIn, hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(require_permission("novedades"))):
    existente = ctx.obtener(id_)["novedad"]["texto"]
    return nov.guardar(ctx, id_, body.version, user["username"], texto=body.texto, inicio=body.inicio, dias=body.dias,
                       fin=body.fin, accion="novedad_modificada" if existente else "novedad_registrada", hoy=hoy)


class FinalizarIn(BaseModel):
    version: str | None = None


@router.post("/novedades/{id_}/finalizar", tags=["novedades"])
def novedad_finalizar(id_: str, body: FinalizarIn, hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(require_permission("novedades"))):
    return nov.finalizar(ctx, id_, body.version, user["username"], hoy)


@router.get("/novedades-catalogo", tags=["novedades"])
def novedades_catalogo(ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    """Textos de novedad ya usados en el Excel y tipos configurados (para autocompletar)."""
    c = ctx.reglas.columnas
    usados = sorted({r["novedad"]["texto"] for r in ctx.registros() if r["novedad"]["texto"]})
    return {"usados": usados, "tipos": list(ctx.reglas.tipos.values())}


# ---------------------------------------------------------------- partes
@router.get("/partes/criterios", tags=["partes"])
def partes_criterios(ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return partes.criterios(ctx.reglas)


@router.get("/partes/{criterio}", tags=["partes"])
def partes_consultar(criterio: str, valor: str | None = None, hoy: datetime = Depends(fecha_corte),
                     f: flt.Filtros = Depends(filtros_dep), ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    """Parte de un criterio combinado con filtros adicionales (Y entre campos, O dentro de un campo)."""
    sel = flt.aplicar(ctx.registros(hoy), f, ctx.reglas)
    res = partes.consultar(sel, ctx.reglas, criterio, valor)
    res["filtros"] = f.activos()
    return res


@router.get("/reglas", tags=["partes"])
def reglas_vigentes(ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    """Reglas efectivas (solo lectura) para transparencia del cálculo."""
    r = ctx.reglas.raw
    return {"categorias": r["categorias"], "novedades": r["novedades"], "aptitud_excluyente": r.get("aptitud_excluyente", [])}


# ------------------------------------------------------------ exportación
@router.get("/export/excel", tags=["exportacion"])
def export_excel(bg: BackgroundTasks, ctx: Context = Depends(get_ctx), user=Depends(require_permission("exportar"))):
    tmp = exp.copia_excel(ctx)
    bg.add_task(tmp.unlink, missing_ok=True)
    return FileResponse(tmp, media_type=XLSX, filename=archivo.nombre_descarga(ctx))


@router.get("/export/parte/{criterio}", tags=["exportacion"])
def export_parte(criterio: str, valor: str | None = None, hoy: datetime = Depends(fecha_corte),
                 f: flt.Filtros = Depends(filtros_dep), ctx: Context = Depends(get_ctx), user=Depends(require_permission("exportar"))):
    sel = flt.aplicar(ctx.registros(hoy), f, ctx.reglas)
    res = partes.consultar(sel, ctx.reglas, criterio, valor)
    extra = "; ".join(f"{k}: {','.join(map(str, v)) if isinstance(v, list) else v}" for k, v in f.activos().items())
    titulo = res["criterio"]["nombre"] + (f" - {valor}" if valor else "") + (f" [{extra}]" if extra else "") + f" ({hoy.strftime('%Y-%m-%d %H:%M')})"
    data = exp.listado_xlsx(ctx, titulo, res["parte"], res["funcionarios"])
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="parte_{criterio}.xlsx"'})


# -------------------------------------------------------------- auditoría
@router.get("/auditoria", tags=["auditoria"])
def auditoria(funcionario_id: str | None = None, usuario: str | None = None, campo: str | None = None,
              page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200),
              ctx: Context = Depends(get_ctx), user=Depends(require_permission("auditoria"))):
    total, items = ctx.audit.listar(funcionario_id, usuario, campo, page, size)
    return {"total": total, "items": items}


# ------------------------------------------------ reglas de novedades editables
class CambioRegla(BaseModel):
    texto: str = Field(min_length=1, max_length=200)
    efecto: str | None = None
    tipo: str | None = None
    restaurar: bool = False


class CambioTipo(BaseModel):
    tipo: str | None = Field(None, max_length=60)
    crear: bool = False                # crea un tipo nuevo (requiere nombre; color opcional)
    nombre: str | None = Field(None, max_length=40)
    color: str | None = Field(None, max_length=7)
    eliminar: bool = False             # elimina el tipo (solo si ninguna novedad real lo usa)
    reponer: bool = False              # vuelve a mostrar un tipo base eliminado
    efecto: str | None = None          # excluye | no_excluye | ignora | segun_texto (quita el efecto fijo del tipo)
    aparte: bool | None = None         # mostrar este tipo como parte aparte en las formaciones
    restaurar: bool = False


class CambiosIn(BaseModel):
    cambios: list[CambioRegla] = Field(default_factory=list, max_length=200)
    tipos: list[CambioTipo] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def _algo(self):
        if not self.cambios and not self.tipos:
            raise ValueError("Indique al menos un cambio")
        return self


@router.get("/reglas/novedades", tags=["reglas"])
def reglas_catalogo(hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(require_permission("reglas"))):
    return rn.catalogo(ctx, hoy)


@router.post("/reglas/novedades/simular", tags=["reglas"])
def reglas_simular(body: CambiosIn, hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(require_permission("reglas"))):
    return rn.simular(ctx, [c.model_dump() for c in body.cambios], hoy, [t.model_dump() for t in body.tipos])


@router.put("/reglas/novedades", tags=["reglas"])
def reglas_aplicar(body: CambiosIn, ctx: Context = Depends(get_ctx), user=Depends(require_permission("reglas"))):
    return rn.aplicar(ctx, [c.model_dump() for c in body.cambios], user["username"], [t.model_dump() for t in body.tipos])


@router.get("/reglas/verificacion", tags=["reglas"])
def reglas_verificacion(hoy: datetime = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return rn.verificacion(ctx, hoy)


# ------------------------------------------------------------- formaciones
class FormacionIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    fecha: str
    hora: str | None = None            # HH:MM; con ella se evalúan las novedades que tienen horas
    descripcion: str | None = Field(None, max_length=300)
    filtros: dict[str, list[str]] = {}


class MarcaIn(BaseModel):
    funcionario_id: str
    presente: bool = True


class AdicionIn(BaseModel):
    funcionario_id: str


@router.get("/formaciones", tags=["formaciones"])
def formaciones_list(ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return fm.listar(ctx)


@router.post("/formaciones", tags=["formaciones"])
def formaciones_crear(body: FormacionIn, ctx: Context = Depends(get_ctx), user=Depends(require_permission("formacion"))):
    return fm.crear(ctx, body.nombre, body.fecha, body.descripcion, body.filtros, user["username"], body.hora)


@router.get("/formaciones/{fid}", tags=["formaciones"])
def formaciones_get(fid: int, ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return fm.detalle(ctx, fid)


@router.post("/formaciones/{fid}/marcar", tags=["formaciones"])
def formaciones_marcar(fid: int, body: MarcaIn, ctx: Context = Depends(get_ctx), user=Depends(require_permission("formacion"))):
    return fm.marcar(ctx, fid, body.funcionario_id, body.presente, user["username"])


@router.post("/formaciones/{fid}/adicionar", tags=["formaciones"])
def formaciones_adicionar(fid: int, body: AdicionIn, ctx: Context = Depends(get_ctx), user=Depends(require_permission("formacion"))):
    return fm.adicionar(ctx, fid, body.funcionario_id, user["username"])


class InstanteIn(BaseModel):
    fecha: str
    hora: str


@router.post("/formaciones/{fid}/instante", tags=["formaciones"])
def formaciones_instante(fid: int, body: InstanteIn, ctx: Context = Depends(get_ctx), user=Depends(require_permission("formacion"))):
    return fm.cambiar_instante(ctx, fid, body.fecha, body.hora, user["username"])


@router.post("/formaciones/{fid}/cerrar", tags=["formaciones"])
def formaciones_cerrar(fid: int, ctx: Context = Depends(get_ctx), user=Depends(require_permission("formacion"))):
    return fm.cambiar_estado(ctx, fid, "cerrada", user["username"])


@router.post("/formaciones/{fid}/reabrir", tags=["formaciones"])
def formaciones_reabrir(fid: int, ctx: Context = Depends(get_ctx), user=Depends(require_permission("formacion"))):
    return fm.cambiar_estado(ctx, fid, "abierta", user["username"])


@router.delete("/formaciones/{fid}", tags=["formaciones"])
def formaciones_eliminar(fid: int, ctx: Context = Depends(get_ctx), user=Depends(require_permission("formacion"))):
    fm.eliminar(ctx, fid, user["username"])
    return {"eliminada": fid}


@router.get("/export/formacion/{fid}", tags=["exportacion"])
def export_formacion(fid: int, ctx: Context = Depends(get_ctx), user=Depends(require_permission("exportar"))):
    data = fm.exportar(ctx, fid)
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="formacion_{fid}.xlsx"'})
