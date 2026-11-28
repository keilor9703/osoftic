"""Carga manual del Excel de trabajo: validación, respaldo y reemplazo atómico."""
import io
import json
import os
from datetime import datetime, timezone

import openpyxl

from ..core.errors import ValidationFailed
from .context import Context


def _meta_path(ctx: Context):
    return ctx.repo.path.with_suffix(".meta.json")


def _leer_meta(ctx: Context) -> dict:
    try:
        return json.loads(_meta_path(ctx).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def nombre_descarga(ctx: Context) -> str:
    return _leer_meta(ctx).get("nombre_original") or ctx.repo.path.name


def estado(ctx: Context) -> dict:
    R = ctx.reglas
    respaldo = ctx.syncer.estado() if getattr(ctx, "syncer", None) else {"activa": False, "error": None}
    if not ctx.repo.path.exists():
        return {"cargado": False, "hoja": R.hoja, "respaldo": respaldo}
    snap = ctx.repo.snapshot()
    c = R.columnas
    registros = sum(1 for _, r in snap["rows"] if r.get(c["nombre"]) is not None or r.get(c["grado"]) is not None)
    st = ctx.repo.path.stat()
    return {"cargado": True, "hoja": R.hoja, "respaldo": respaldo, "registros": registros, "columnas": len(snap["columns"]),
            "modificado": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds"),
            **{k: v for k, v in _leer_meta(ctx).items()}}


def cargar(ctx: Context, nombre: str, data: bytes, usuario: str) -> dict:
    R, c = ctx.reglas, ctx.reglas.columnas
    if len(data) > ctx.settings.max_upload_mb * 1024 * 1024:
        raise ValidationFailed(f"El archivo supera {ctx.settings.max_upload_mb} MB")
    if not nombre.lower().endswith(".xlsx") or data[:2] != b"PK":
        raise ValidationFailed("El archivo debe ser un Excel .xlsx")
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    except Exception:
        raise ValidationFailed("No se pudo leer el archivo: no parece un Excel válido o está dañado")
    try:
        _, cols, rows = ctx.repo._parse(wb)  # valida que exista la hoja configurada
    finally:
        wb.close()
    faltan = [v for v in c.values() if v not in cols]
    if faltan:
        raise ValidationFailed(f"En la hoja '{R.hoja}' faltan las columnas: {', '.join(faltan)}. No se cargó el archivo.")
    personas = [rec for _, rec in rows if rec.get(c["nombre"]) is not None or rec.get(c["grado"]) is not None]
    if not personas:
        raise ValidationFailed(f"La hoja '{R.hoja}' no tiene funcionarios")
    ceds = [str(r.get(c["cedula"])) for r in personas if r.get(c["cedula"]) is not None]
    avisos = []
    if len(ceds) != len(set(ceds)):
        avisos.append(f"{len(ceds) - len(set(ceds))} cédula(s) repetida(s): revise el archivo")
    if len(ceds) < len(personas):
        avisos.append(f"{len(personas) - len(ceds)} funcionario(s) sin cédula")
    sin_grado = [r for r in personas if R.categoria_de(r.get(c["grado"])) is None]
    if sin_grado:
        avisos.append(f"{len(sin_grado)} funcionario(s) con grado no clasificado en las reglas")

    previo = estado(ctx)
    with ctx.repo._file_lock():
        if ctx.repo.path.exists():
            ctx.repo._backup()
        tmp = ctx.repo.path.with_name(f".{ctx.repo.path.stem}.upload.xlsx")
        tmp.write_bytes(data)
        os.replace(tmp, ctx.repo.path)
        _meta_path(ctx).write_text(json.dumps({
            "nombre_original": os.path.basename(nombre), "cargado_por": usuario,
            "cargado_en": datetime.now(timezone.utc).isoformat(timespec="seconds")}), encoding="utf-8")
        ctx.repo._cache = None
    ctx.audit.registrar(usuario, "archivo_cargado", "", "", [{
        "campo": "ARCHIVO", "anterior": (previo.get("nombre_original") or f"{previo['registros']} registros") if previo["cargado"] else None,
        "nuevo": f"{os.path.basename(nombre)} ({len(personas)} registros)"}])
    return {**estado(ctx), "avisos": avisos}
