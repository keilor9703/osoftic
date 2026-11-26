"""Exportaciones: Excel actualizado (copia íntegra) y listados de partes."""
import io
import shutil
import tempfile
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from .context import Context


def copia_excel(ctx: Context) -> Path:
    """Copia consistente del Excel vigente (bajo el bloqueo de escritura)."""
    with ctx.repo._file_lock():
        tmp = Path(tempfile.mkstemp(suffix=".xlsx")[1])
        shutil.copy2(ctx.repo.path, tmp)
    return tmp


def listado_xlsx(ctx: Context, titulo: str, parte: dict, funcionarios: list[dict]) -> bytes:
    """Excel nuevo con el parte y su relación de funcionarios (columnas reales del origen)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Parte"[:31]
    ws.append([titulo]); ws["A1"].font = Font(bold=True, size=14)
    ws.append(["Parte", parte["texto"], "Total", parte["total"]])
    ws.append([c["nombre"] for c in parte["categorias"]])
    ws.append([c["cantidad"] for c in parte["categorias"]])
    ws.append([])
    cols = ctx.columnas
    ws.append(cols + ["ESTADO DISPONIBILIDAD"])
    head = ws.max_row
    for cell in ws[head]:
        cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor="1F3A5F")
        cell.alignment = Alignment(horizontal="center")
    for r in funcionarios:
        ws.append([r["datos"].get(k) for k in cols] + ["DISPONIBLE" if r["disponible"] else "NO DISPONIBLE"])
    for i, k in enumerate(cols + ["ESTADO DISPONIBILIDAD"], 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = min(40, max(10, len(k) + 4))
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()
