from datetime import date
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from ..core.config import Settings
from ..core.security import ROLE_PERMISSIONS, authenticate, create_token
from ..services import dashboard as dash, export as exp, novedades as nov, partes, personal
from ..services.context import Context
from .deps import current_user, fecha_corte, get_ctx, require_permission

router = APIRouter(prefix="/api")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ----------------------------------------------------------------- auth
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


@router.post("/auth/login", tags=["auth"])
def login(body: LoginIn, ctx: Context = Depends(get_ctx)):
    u = authenticate(body.username, body.password)
    if not u:
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    return {"access_token": create_token(u, ctx.settings), "token_type": "bearer",
            "user": {"username": u["username"], "name": u["nombre"], "role": u["role"],
                     "permisos": sorted(ROLE_PERMISSIONS[u["role"]])}}


@router.get("/auth/me", tags=["auth"])
def me(user=Depends(current_user)):
    return {**user, "permisos": sorted(ROLE_PERMISSIONS.get(user["role"], []))}


@router.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


# ------------------------------------------------------------ dashboard
@router.get("/dashboard", tags=["dashboard"])
def dashboard(hoy: date = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return dash.construir(ctx, ctx.registros(hoy), hoy)


# ------------------------------------------------------------- personal
@router.get("/personal", tags=["personal"])
def personal_list(q: str | None = None, grado: str | None = None, categoria: str | None = None,
                  grupo: str | None = None, aptitud: str | None = None, turno: str | None = None,
                  novedad: str | None = None, novedad_tipo: str | None = None, disponible: bool | None = None,
                  estado_novedad: str | None = None, sort: str | None = None, order: str = Query("asc", pattern="^(asc|desc)$"),
                  page: int = Query(1, ge=1), size: int = Query(25, ge=1, le=500),
                  hoy: date = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return personal.listar(ctx, ctx.registros(hoy), q=q, grado=grado, categoria=categoria, grupo=grupo,
                           aptitud=aptitud, turno=turno, novedad=novedad, novedad_tipo=novedad_tipo,
                           disponible=disponible, estado_novedad=estado_novedad, sort=sort, order=order,
                           page=page, size=size)


@router.get("/personal/facetas", tags=["personal"])
def personal_facetas(hoy: date = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return personal.facetas(ctx, ctx.registros(hoy))


@router.get("/personal/{id_}", tags=["personal"])
def personal_get(id_: str, hoy: date = Depends(fecha_corte), ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return ctx.obtener(id_, hoy)


class EditIn(BaseModel):
    version: str | None = Field(None, description="versión leída; si cambió -> 409")
    cambios: dict[str, Any]


@router.patch("/personal/{id_}", tags=["personal"])
def personal_patch(id_: str, body: EditIn, ctx: Context = Depends(get_ctx), user=Depends(require_permission("editar"))):
    return personal.actualizar(ctx, id_, body.version, body.cambios, user["username"])


# ------------------------------------------------------------ novedades
class NovedadIn(BaseModel):
    version: str | None = None
    texto: str = Field(min_length=1, max_length=200)
    inicio: str | None = None
    dias: int | None = Field(None, ge=0, le=3660)
    fin: str | None = None


@router.get("/novedades", tags=["novedades"])
def novedades_list(tipo: str | None = None, estado: str | None = Query(None, description="activas|vigente|por_vencer|vencida"),
                   q: str | None = None, sort: str = "jerarquia", order: str = "asc", hoy: date = Depends(fecha_corte),
                   ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return nov.listar(ctx, ctx.registros(hoy), tipo=tipo, estado=estado, q=q, sort=sort, order=order)


@router.put("/novedades/{id_}", tags=["novedades"])
def novedad_guardar(id_: str, body: NovedadIn, ctx: Context = Depends(get_ctx), user=Depends(require_permission("novedades"))):
    existente = ctx.obtener(id_)["novedad"]["texto"]
    return nov.guardar(ctx, id_, body.version, user["username"], texto=body.texto, inicio=body.inicio, dias=body.dias,
                       fin=body.fin, accion="novedad_modificada" if existente else "novedad_registrada")


class FinalizarIn(BaseModel):
    version: str | None = None


@router.post("/novedades/{id_}/finalizar", tags=["novedades"])
def novedad_finalizar(id_: str, body: FinalizarIn, ctx: Context = Depends(get_ctx), user=Depends(require_permission("novedades"))):
    return nov.finalizar(ctx, id_, body.version, user["username"])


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
def partes_consultar(criterio: str, valor: str | None = None, hoy: date = Depends(fecha_corte),
                     ctx: Context = Depends(get_ctx), user=Depends(current_user)):
    return partes.consultar(ctx.registros(hoy), ctx.reglas, criterio, valor)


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
    return FileResponse(tmp, media_type=XLSX, filename=ctx.settings.excel_path.name)


@router.get("/export/parte/{criterio}", tags=["exportacion"])
def export_parte(criterio: str, valor: str | None = None, hoy: date = Depends(fecha_corte),
                 ctx: Context = Depends(get_ctx), user=Depends(require_permission("exportar"))):
    res = partes.consultar(ctx.registros(hoy), ctx.reglas, criterio, valor)
    titulo = res["criterio"]["nombre"] + (f" - {valor}" if valor else "") + f" ({hoy.isoformat()})"
    data = exp.listado_xlsx(ctx, titulo, res["parte"], res["funcionarios"])
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="parte_{criterio}.xlsx"'})


# -------------------------------------------------------------- auditoría
@router.get("/auditoria", tags=["auditoria"])
def auditoria(funcionario_id: str | None = None, usuario: str | None = None, campo: str | None = None,
              page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200),
              ctx: Context = Depends(get_ctx), user=Depends(require_permission("auditoria"))):
    total, items = ctx.audit.listar(funcionario_id, usuario, campo, page, size)
    return {"total": total, "items": items}
