import shutil
from datetime import datetime
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.core.config import ROOT, Settings
from app.main import create_app

HEAD = ["No.", "GR", "APELLIDOS Y NOMBRES", "CÉDULA", "PLACA", "CELULAR", "CORREO_ELECTRONICO", "GRUPO",
        "DEPENDENCIA", "CARGO", "NACIMIENTO", "MES NACIMIENTO", "RH", "ESTADO CIVIL", "GENERO", "APTITUD",
        "T. DESCANSO", "NOVEDAD", "INICIO NOVEDAD", "DIAS NOVEDAD", "PRESENTACIÓN", "BRIGADISTA"]

# (grado, nombre, grupo, aptitud, turno, novedad, inicio, dias, fin)
D = datetime
FILAS = [
    ("TC", "ALFA UNO", "GUSOF", "APTO", "A", None, None, None, None),
    ("MY", "BRAVO DOS", "GUSOF", "APTO", "B ", "VACACIONES", D(2026, 9, 26), 30, D(2026, 10, 26)),
    ("IT", "CHARLIE TRES", "GUDES", "APTO", "C", " ", None, None, None),                 # espacio = sin novedad
    ("SI", "DELTA CUATRO", "GUDES", "APTO", "A", "CURSO ASCENSO", D(2026, 9, 14), 89, D(2026, 12, 12)),
    ("SI", "ECHO CINCO", "GUSAP", "NO APTO", "B", "RESPONSABLE TIC DIPON", None, None, None),  # administrativa
    ("PT", "FOXTROT SEIS", "GUSAP", "APTO", "C", "INCAPACIDAD TOTAL", D(2026, 9, 16), 28, D(2026, 10, 14)),
    ("PP", "GOLF SIETE", "GUSOF", "APTO", "A", "ESTADO DE GESTACIÓN - TRABAJO EN CASA", D(2026, 9, 15), 30, D(2026, 10, 15)),
    ("PT", "HOTEL OCHO", "CSIRT", "Reubicación Laboral", "B", "NOVEDAD RARA", None, None, None),  # sin clasificar
    ("ADS17", "INDIA NUEVE", "GUSOF", "APTO", None, None, None, None, None),            # civil
    ("PRO04", "JULIET DIEZ", "GUSOF", "APTO", "A", "VACACIONES", D(2025, 10, 1), 25, D(2025, 10, 26)),  # vencida
    ("ZZ", "KILO ONCE", "GUSOF", "APTO", "A", None, None, None, None),                   # grado desconocido
]


def build_xlsx(path: Path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "OFTIC 2026"
    ws.append(HEAD)
    for i, (gr, nom, grupo, apt, turno, nov, ini, dias, fin) in enumerate(FILAS, 1):
        row = [None] * len(HEAD)
        row[0], row[1], row[2], row[3] = i, gr, nom, 1000 + i
        row[7], row[15], row[16], row[17], row[18], row[19], row[20] = grupo, apt, turno, nov, ini, dias, fin
        row[10] = D(1990, 1, i)
        ws.append(row)
    ws["T3"].number_format = "0"
    for r in range(2, 2 + len(FILAS)):
        ws.cell(r, 19).number_format = "dd/mm/yyyy"
    ws.cell(20, 21, " ")  # celda basura como en el archivo real
    ws.column_dimensions["C"].width = 33
    ws.auto_filter.ref = "A1:V12"
    ws.freeze_panes = "A2"
    h = wb.create_sheet("Hoja1"); h.append(["No.", "GR"]); h.sheet_state = "hidden"
    wb.save(path)


@pytest.fixture()
def env(tmp_path):
    xlsx = tmp_path / "OFTIC.xlsx"
    build_xlsx(xlsx)
    s = Settings(excel_path=xlsx, backup_dir=tmp_path / "bk", audit_db=tmp_path / "audit.db",
                 reglas_path=ROOT / "backend" / "config" / "reglas.yaml", jwt_secret="test-secret-0123456789abcdef0123")
    app = create_app(s)
    return app, xlsx, tmp_path


@pytest.fixture()
def client(env):
    app, xlsx, tmp = env
    c = TestClient(app)
    tok = c.post("/api/auth/login", json={"username": "admin", "password": "osoftic2026"}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {tok}"
    c.xlsx, c.tmp = xlsx, tmp
    return c


HOY = "2026-10-01"
