import shutil
from collections import Counter

import openpyxl
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import ROOT
from app.core.errors import ValidationFailed
from app.services.reglas import load_reglas
from tests.conftest import HOY

Q = f"?fecha={HOY}"


def dash(c):
    return c.get("/api/dashboard" + Q).json()


# ---------------------------------------------------------------- reglas
def test_reglas_reales_sin_grado_duplicado():
    r = load_reglas(ROOT / "backend/config/reglas.yaml")
    todos = [g for c in r.categorias for g in c.grados]
    assert len(todos) == len(set(todos))
    assert [r.categoria_de(g) for g in ("TC", "SI", "PT", "PP", "ADS17", "XX")] == [
        "oficiales", "nivel_ejecutivo", "patrulleros", "patrulleros_policia", "civiles", None]


def test_grado_en_dos_categorias_se_rechaza(tmp_path):
    p = tmp_path / "r.yaml"
    txt = (ROOT / "backend/config/reglas.yaml").read_text().replace("grados: [PT]", "grados: [PT, SI]")
    p.write_text(txt)
    with pytest.raises(ValidationFailed):
        load_reglas(p)


# ------------------------------------------------------- cálculo del parte
def test_parte_efectiva_coincide_con_conteo_independiente_pandas(client):
    df = pd.read_excel(client.xlsx, sheet_name="OFTIC 2026").dropna(subset=["APELLIDOS Y NOMBRES"])
    g = Counter(df["GR"])
    esperado = [g["TC"] + g["MY"], g["IT"] + g["SI"], g["PT"], g["PP"], g["ADS17"] + g["PRO04"]]
    d = dash(client)
    assert d["partes"]["efectiva"]["valores"] == esperado
    assert d["partes"]["efectiva"]["sin_clasificar"] == 1      # grado "ZZ" no se cuenta en las 5 cifras
    assert d["kpis"]["fuerza_efectiva"] == len(df)


def test_disponible_novedades_y_efectos(client):
    d = dash(client)
    # Excluyen: MY vacaciones, SI curso, PT incapacidad, PT novedad rara (prudente).
    # No excluyen: responsable TIC, gestación en casa, vacaciones vencida (2025), espacio en blanco.
    assert d["partes"]["disponible"]["valores"] == [1, 2, 0, 1, 2]
    assert d["kpis"]["fuerza_disponible"] == 11 - 4
    nov = {k: v["total"] for k, v in d["alertas"].items()}
    assert nov["vencidas"] == 1 and nov["novedad_sin_clasificar"] == 1 and nov["grado_sin_clasificar"] == 1
    assert d["kpis"]["porcentaje_disponibilidad"] == round(100 * 7 / 11, 1)


def test_espacio_en_blanco_no_es_novedad(client):
    p = client.get("/api/personal" + Q + "&q=CHARLIE").json()["items"][0]
    assert p["novedad"]["texto"] is None and p["disponible"]


def test_sin_duplicados_en_listado(client):
    ids = [r["id"] for r in client.get("/api/personal" + Q + "&size=500").json()["items"]]
    assert len(ids) == len(set(ids)) == 11


def test_criterios_dinamicos(client):
    r = client.get("/api/partes/vacaciones" + Q).json()
    assert r["parte"]["total"] == 1 and r["parte"]["valores"][0] == 1  # solo la vigente
    r = client.get("/api/partes/por_grupo" + Q + "&valor=gudes").json()
    assert r["parte"]["total"] == 2
    assert client.get("/api/partes/por_grupo" + Q).status_code == 422
    assert client.get("/api/partes/no_existe" + Q).status_code == 404


# -------------------------------------------------- filtros y paginación
def test_filtros_orden_paginacion(client):
    r = client.get("/api/personal" + Q + "&grupo=GUSOF&sort=APELLIDOS Y NOMBRES&order=desc&size=2&page=1").json()
    assert r["total"] == 6 and len(r["items"]) == 2
    nombres = [x["datos"]["APELLIDOS Y NOMBRES"] for x in r["items"]]
    assert nombres == sorted(nombres, reverse=True)
    assert client.get("/api/personal" + Q + "&turno=B").json()["total"] == 3  # "B " normalizado
    assert client.get("/api/personal" + Q + "&disponible=false").json()["total"] == 4


# ------------------------------------------------- edición y concurrencia
def test_editar_novedad_recalcula_y_audita(client):
    ant = dash(client)["kpis"]["fuerza_disponible"]
    p = client.get("/api/personal" + Q + "&q=ALFA").json()["items"][0]
    r = client.put(f"/api/novedades/{p['id']}", json={"version": p["version"], "texto": "VACACIONES",
                                                     "inicio": "2026-10-01", "dias": 15})
    assert r.status_code == 200, r.text
    assert dash(client)["kpis"]["fuerza_disponible"] == ant - 1
    assert r.json()["funcionario"]["novedad"]["fin"] == "2026-10-16"
    a = client.get("/api/auditoria").json()
    campos = {x["campo"]: x for x in a["items"]}
    assert campos["NOVEDAD"]["valor_anterior"] is None and campos["NOVEDAD"]["valor_nuevo"] == "VACACIONES"
    assert campos["NOVEDAD"]["usuario"] == "admin" and campos["DIAS NOVEDAD"]["valor_nuevo"] == "15"
    # finalizar
    p = client.get(f"/api/personal/{p['id']}" + Q).json()
    f = client.post(f"/api/novedades/{p['id']}/finalizar", json={"version": p["version"]})
    assert f.status_code == 200 and dash(client)["kpis"]["fuerza_disponible"] == ant


def test_conflicto_de_version_409(client):
    p = client.get("/api/personal" + Q + "&q=ALFA").json()["items"][0]
    ok = client.patch(f"/api/personal/{p['id']}", json={"version": p["version"], "cambios": {"CELULAR": "3001112233"}})
    assert ok.status_code == 200
    viejo = client.patch(f"/api/personal/{p['id']}", json={"version": p["version"], "cambios": {"CELULAR": "999"}})
    assert viejo.status_code == 409


def test_cambio_externo_en_excel_se_detecta(client):
    p = client.get("/api/personal" + Q + "&q=ALFA").json()["items"][0]
    wb = openpyxl.load_workbook(client.xlsx); wb["OFTIC 2026"]["F2"] = 123; wb.save(client.xlsx)  # alguien edita el Excel
    r = client.patch(f"/api/personal/{p['id']}", json={"version": p["version"], "cambios": {"RH": "O+"}})
    assert r.status_code == 409


def test_validaciones(client):
    p = client.get("/api/personal" + Q + "&q=ALFA").json()["items"][0]
    bad = lambda body: client.patch(f"/api/personal/{p['id']}", json={"version": p["version"], "cambios": body}).status_code
    assert bad({"COLUMNA_INVENTADA": "x"}) == 422
    assert bad({"No.": 99}) == 422                       # no editable
    assert bad({"NACIMIENTO": "no-es-fecha"}) == 422
    assert bad({"CÉDULA": 1002}) == 422                  # duplicada
    assert client.put(f"/api/novedades/{p['id']}", json={"texto": "X", "inicio": "2026-10-10", "fin": "2026-10-01"}).status_code == 422


# ---------------------------------------------------- integridad del Excel
def test_escritura_conserva_estructura_y_hace_respaldo(client):
    antes = openpyxl.load_workbook(client.xlsx)
    p = client.get("/api/personal" + Q + "&q=ALFA").json()["items"][0]
    client.put(f"/api/novedades/{p['id']}", json={"version": p["version"], "texto": "COMISION EN X", "inicio": "2026-10-01", "dias": 5})
    despues = openpyxl.load_workbook(client.xlsx)
    assert [(s.title, s.sheet_state) for s in antes] == [(s.title, s.sheet_state) for s in despues]
    a, b = antes["OFTIC 2026"], despues["OFTIC 2026"]
    assert [c.value for c in a[1]] == [c.value for c in b[1]]
    assert a.dimensions == b.dimensions and b.auto_filter.ref == a.auto_filter.ref and b.freeze_panes == "A2"
    assert b.column_dimensions["C"].width == 33
    assert b["S2"].number_format == "dd/mm/yyyy"          # formato de fecha preservado
    cambiadas = [(c.coordinate) for ra, rb in zip(a.iter_rows(), b.iter_rows()) for c, d in zip(ra, rb) if c.value != d.value]
    assert set(cambiadas) == {"R2", "S2", "T2", "U2"}      # solo las celdas de la novedad
    assert len(list((client.tmp / "bk").glob("*.xlsx"))) == 1
    assert not list(client.tmp.glob(".*.tmp.xlsx"))


def test_exportaciones(client):
    r = client.get("/api/export/excel")
    assert r.status_code == 200 and r.content[:2] == b"PK"
    r = client.get("/api/export/parte/disponible" + Q)
    assert r.status_code == 200
    (client.tmp / "x.xlsx").write_bytes(r.content)
    ws = openpyxl.load_workbook(client.tmp / "x.xlsx").active
    assert ws["B2"].value == "1-2-0-1-2"


# ------------------------------------------------------- seguridad
def test_autenticacion_y_permisos(env):
    app, *_ = env
    c = TestClient(app)
    assert c.get("/api/dashboard").status_code == 401
    assert c.post("/api/auth/login", json={"username": "admin", "password": "mala"}).status_code == 401
    t = c.post("/api/auth/login", json={"username": "consulta", "password": "consulta2026"}).json()["access_token"]
    h = {"Authorization": f"Bearer {t}"}
    assert c.get("/api/dashboard", headers=h).status_code == 200
    assert c.patch("/api/personal/1001", json={"cambios": {"RH": "O+"}}, headers=h).status_code == 403
    assert c.get("/api/auditoria", headers=h).status_code == 403
    assert c.get("/api/dashboard", headers={"Authorization": "Bearer basura"}).status_code == 401


def test_relacion_del_parte_agrupada_por_categoria_y_coincide_con_cifras(client):
    r = client.get("/api/partes/efectiva" + Q).json()
    cats = [f["categoria"] for f in r["funcionarios"]]
    orden = ["oficiales", "nivel_ejecutivo", "patrulleros", "patrulleros_policia", "civiles", None]
    assert cats == sorted(cats, key=orden.index)
    for c, n in zip(orden, r["parte"]["valores"]):
        assert cats.count(c) == n


def test_listados_en_orden_jerarquico(client):
    grados = lambda items: [f["datos"]["GR"] for f in items]
    esperado = ["TC", "MY", "IT", "SI", "SI", "PT", "PT", "PP", "ADS17", "PRO04", "ZZ"]   # el archivo trae PT, PP, PT
    assert grados(client.get("/api/personal" + Q + "&size=500").json()["items"]) == esperado
    assert grados(client.get("/api/partes/efectiva" + Q).json()["funcionarios"]) == esperado
    assert grados(client.get("/api/novedades" + Q + "&estado=").json()["items"]) == ["MY", "SI", "SI", "PT", "PT", "PP", "PRO04"]
    r = client.get("/api/personal" + Q + "&sort=GR&order=desc&size=500").json()["items"]
    assert grados(r)[0] == "ZZ" and grados(r)[-1] == "TC"
    assert [g["valor"] for g in client.get("/api/personal/facetas" + Q).json()["grado"]] == ["TC", "MY", "IT", "SI", "PT", "PP", "ADS17", "PRO04", "ZZ"]
    d = dash(client)["graficos"]["por_grado"]
    assert [g["nombre"] for g in d] == ["TC", "MY", "IT", "SI", "PT", "PP", "ADS17", "PRO04", "ZZ"]


# ------------------------------------------------ filtros combinados (Y entre campos, O dentro de un campo)
def test_filtros_combinados_turno_categoria_novedad(client):
    r = client.get("/api/personal" + Q + "&turno=A&categoria=nivel_ejecutivo&novedad=con").json()
    assert r["total"] == 1 and r["items"][0]["datos"]["APELLIDOS Y NOMBRES"] == "DELTA CUATRO"
    assert r["parte"]["efectiva"]["valores"] == [0, 1, 0, 0, 0]
    assert r["parte"]["disponible"]["valores"] == [0, 0, 0, 0, 0]      # el curso lo excluye
    assert r["parte"]["novedades"]["valores"] == [0, 1, 0, 0, 0]


def test_valores_multiples_dentro_de_un_campo(client):
    assert client.get("/api/personal" + Q + "&turno=A|B").json()["total"] == 8      # turno A o B
    assert client.get("/api/personal" + Q + "&turno=A|B&grupo=GUSOF").json()["total"] == 5
    r = client.get("/api/personal" + Q + "&novedad=VACACIONES|INCAPACIDAD TOTAL").json()
    assert r["total"] == 3


def test_parte_con_varios_filtros_a_la_vez(client):
    r = client.get("/api/partes/disponible" + Q + "&turno=A|B&categoria=oficiales").json()
    assert r["parte"]["total"] == 1 and r["parte"]["valores"] == [1, 0, 0, 0, 0]   # ALFA; BRAVO está de vacaciones
    r = client.get("/api/partes/novedades" + Q + "&grupo=GUSAP&turno=B|C").json()
    assert r["parte"]["total"] == 2 and r["filtros"] == {"grupo": ["GUSAP"], "turno": ["B", "C"]}
    r = client.get("/api/partes/por_grupo" + Q + "&valor=GUSOF&turno=A&categoria=civiles|patrulleros_policia").json()
    assert r["parte"]["valores"] == [0, 0, 0, 1, 1]


def test_dashboard_filtrado_recalcula_todo(client):
    d = client.get("/api/dashboard" + Q + "&grupo=GUSOF&turno=A").json()
    assert d["kpis"]["fuerza_efectiva"] == 4 and d["filtros"]["total_filtrado"] == 4 and d["filtros"]["total_sin_filtrar"] == 11
    assert d["partes"]["efectiva"]["sin_clasificar"] == 1
    assert sum(g["disponibles"] + g["novedades"] for g in d["graficos"]["por_grupo"]) == 4


def test_exportar_parte_filtrado(client):
    r = client.get("/api/export/parte/efectiva" + Q + "&turno=A&categoria=oficiales")
    (client.tmp / "f.xlsx").write_bytes(r.content)
    ws = openpyxl.load_workbook(client.tmp / "f.xlsx").active
    assert ws["B2"].value == "1-0-0-0-0" and "turno: A" in ws["A1"].value


# ------------------------------------------------------------ despliegue: carga manual y producción
import io

from app.core import security
from app.core.config import Settings
from app.main import create_app
from tests.conftest import build_xlsx


@pytest.fixture()
def vacio(tmp_path):
    """Servidor recién desplegado: sin Excel cargado."""
    s = Settings(excel_path=tmp_path / "data" / "OFTIC.xlsx", backup_dir=tmp_path / "bk", audit_db=tmp_path / "a.db",
                 reglas_path=ROOT / "backend/config/reglas.yaml", jwt_secret="test-secret-0123456789abcdef0123")
    c = TestClient(create_app(s))
    tok = c.post("/api/auth/login", json={"username": "admin", "password": "osoftic2026"}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {tok}"
    c.tmp = tmp_path
    return c


def xlsx_bytes(tmp, mutar=None):
    p = tmp / "subir.xlsx"
    build_xlsx(p)
    if mutar:
        wb = openpyxl.load_workbook(p); mutar(wb); wb.save(p)
    return p.read_bytes()


def test_arranca_sin_archivo_y_pide_la_carga(vacio):
    est = vacio.get("/api/archivo/estado").json()
    assert est["cargado"] is False and est["hoja"] == "OFTIC 2026" and est["respaldo"]["activa"] is False
    r = vacio.get("/api/dashboard")
    assert r.status_code == 409 and r.json()["code"] == "sin_archivo"


def test_carga_manual_valida_y_calcula(vacio):
    r = vacio.post("/api/archivo", files={"file": ("SEPTIEMBRE.xlsx", xlsx_bytes(vacio.tmp))})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["cargado"] and j["registros"] == 11 and j["nombre_original"] == "SEPTIEMBRE.xlsx" and j["cargado_por"] == "admin"
    assert any("grado no clasificado" in a for a in j["avisos"])
    assert vacio.get("/api/dashboard?fecha=2026-10-01").json()["kpis"]["fuerza_efectiva"] == 11
    assert 'SEPTIEMBRE.xlsx' in vacio.get("/api/export/excel").headers["content-disposition"]
    # reemplazo: respaldo del anterior y auditoría
    r = vacio.post("/api/archivo", files={"file": ("OTRO.xlsx", xlsx_bytes(vacio.tmp))})
    assert r.status_code == 200 and len(list((vacio.tmp / "bk").glob("*.xlsx"))) == 1
    a = vacio.get("/api/auditoria").json()["items"]
    assert a[0]["accion"] == "archivo_cargado" and "OTRO.xlsx" in a[0]["valor_nuevo"] and "SEPTIEMBRE.xlsx" in a[0]["valor_anterior"]


def test_carga_rechaza_archivos_invalidos_sin_tocar_el_actual(vacio):
    vacio.post("/api/archivo", files={"file": ("ok.xlsx", xlsx_bytes(vacio.tmp))})
    def sin_col(wb):
        ws = wb["OFTIC 2026"]; ws["R1"] = "OTRA COSA"        # renombra la columna NOVEDAD
    def sin_hoja(wb):
        wb["OFTIC 2026"].title = "Hoja distinta"
    for nombre, data, texto in [("mal.xlsx", xlsx_bytes(vacio.tmp, sin_col), "faltan las columnas: NOVEDAD"),
                                ("mal.xlsx", xlsx_bytes(vacio.tmp, sin_hoja), "no existe"),
                                ("virus.exe", b"MZ....", ".xlsx"), ("roto.xlsx", b"PKno-es-un-excel", "Excel válido")]:
        r = vacio.post("/api/archivo", files={"file": (nombre, data)})
        assert r.status_code == 422 and texto in r.json()["detail"], (nombre, r.text)
    assert vacio.get("/api/archivo/estado").json()["nombre_original"] == "ok.xlsx"      # el actual sigue intacto


def test_solo_roles_autorizados_cargan_el_archivo(vacio):
    c = TestClient(vacio.app)
    t = c.post("/api/auth/login", json={"username": "consulta", "password": "consulta2026"}).json()["access_token"]
    r = c.post("/api/archivo", files={"file": ("x.xlsx", b"PK")}, headers={"Authorization": f"Bearer {t}"})
    assert r.status_code == 403
    assert c.post("/api/archivo", files={"file": ("x.xlsx", b"PK")}).status_code == 401


def test_bloqueo_tras_intentos_fallidos(client):
    c = TestClient(client.app)
    for _ in range(security.MAX_FALLOS):
        assert c.post("/api/auth/login", json={"username": "oficial", "password": "x"}).status_code == 401
    assert c.post("/api/auth/login", json={"username": "oficial", "password": "oficial2026"}).status_code == 429
    security._FALLOS.clear()
    assert c.post("/api/auth/login", json={"username": "oficial", "password": "oficial2026"}).status_code == 200


def test_produccion_exige_secretos_y_no_tiene_usuarios_demo(monkeypatch, tmp_path):
    from app.core.config import load_settings
    monkeypatch.setenv("OSOFTIC_ENV", "production")
    monkeypatch.delenv("OSOFTIC_JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        load_settings()
    monkeypatch.setenv("OSOFTIC_JWT_SECRET", "x" * 40)
    monkeypatch.setenv("OSOFTIC_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("OSOFTIC_CORS_ORIGINS", "https://osoftic.vercel.app/, https://otro.app")
    for v in ("ADMIN", "OFICIAL", "CONSULTA"):
        monkeypatch.delenv(f"OSOFTIC_{v}_PASSWORD", raising=False)
    s = load_settings()
    assert s.production and s.cors_origins == ("https://osoftic.vercel.app", "https://otro.app")
    saved = dict(security._USERS)
    try:
        with pytest.raises(RuntimeError, match="OSOFTIC_ADMIN_PASSWORD"):
            create_app(s)
        monkeypatch.setenv("OSOFTIC_ADMIN_PASSWORD", "corta")
        with pytest.raises(RuntimeError, match="10 caracteres"):
            create_app(s)
        monkeypatch.setenv("OSOFTIC_ADMIN_PASSWORD", "una-clave-larga-123")
        c = TestClient(create_app(s))
        assert c.post("/api/auth/login", json={"username": "admin", "password": "osoftic2026"}).status_code == 401   # demo deshabilitado
        assert c.post("/api/auth/login", json={"username": "oficial", "password": "oficial2026"}).status_code == 401
        assert c.post("/api/auth/login", json={"username": "admin", "password": "una-clave-larga-123"}).status_code == 200
        assert c.get("/docs").status_code == 404                        # sin documentación pública
    finally:
        security._USERS.clear(); security._USERS.update(saved)


# ------------------------------------------------ reglas de novedades editables (catálogo, simulador, verificación)
def test_catalogo_de_novedades_y_origen_de_cada_clasificacion(client):
    cat = client.get("/api/reglas/novedades" + Q).json()
    por = {n["texto"]: n for n in cat["novedades"]}
    assert por["VACACIONES"]["personas"] == 2 and por["VACACIONES"]["vigentes"] == 1 and por["VACACIONES"]["origen"] == "regla"
    assert por["RESPONSABLE TIC DIPON"]["efecto"] == "no_excluye"
    assert por["NOVEDAD RARA"]["origen"] == "defecto" and por["NOVEDAD RARA"]["tipo"] == "SIN_CLASIFICAR"
    assert {e["id"] for e in cat["efectos"]} == {"excluye", "no_excluye", "ignora"}


def test_simulador_no_guarda_y_muestra_el_impacto(client):
    antes = dash(client)["partes"]["disponible"]["valores"]
    r = client.post("/api/reglas/novedades/simular" + Q, json={"cambios": [{"texto": "incapacidad total", "efecto": "no_excluye"}]}).json()
    assert r["antes"]["disponible"]["valores"] == antes == [1, 2, 0, 1, 2]
    assert r["despues"]["disponible"]["valores"] == [1, 2, 1, 1, 2]                 # FOXTROT (PT) vuelve a disponibles
    assert r["total_afectados"] == 1 and r["afectados"][0]["antes"]["disponible"] is False and r["afectados"][0]["despues"]["disponible"] is True
    assert dash(client)["partes"]["disponible"]["valores"] == antes                  # nada se guardó
    assert not (client.tmp / "reglas_novedades.json").exists()


def test_aplicar_regla_cambia_los_partes_persiste_y_se_audita(client):
    r = client.put("/api/reglas/novedades", json={"cambios": [{"texto": "NOVEDAD RARA", "efecto": "no_excluye", "tipo": "ADMINISTRATIVA"}]})
    assert r.status_code == 200 and r.json()["cambios"] == 1
    d = dash(client)
    assert d["partes"]["disponible"]["valores"] == [1, 2, 1, 1, 2]                    # HOTEL (PT) ahora disponible
    assert d["alertas"]["novedad_sin_clasificar"]["total"] == 0
    assert (client.tmp / "reglas_novedades.json").exists()
    a = client.get("/api/auditoria").json()["items"][0]
    assert a["accion"] == "regla_modificada" and "NOVEDAD RARA" in a["campo"] and a["valor_nuevo"] == "ADMINISTRATIVA / no_excluye"
    # restaurar: vuelve a la clasificación por defecto
    client.put("/api/reglas/novedades", json={"cambios": [{"texto": "NOVEDAD RARA", "restaurar": True}]})
    assert dash(client)["partes"]["disponible"]["valores"] == [1, 2, 0, 1, 2]


def test_efecto_ignora_no_cuenta_como_novedad_ni_excluye(client):
    ant = dash(client)
    client.put("/api/reglas/novedades", json={"cambios": [{"texto": "RESPONSABLE TIC DIPON", "efecto": "ignora"}]})
    d = dash(client)
    assert d["kpis"]["con_novedad"] == ant["kpis"]["con_novedad"] - 1                  # ya no es "novedad"
    assert d["kpis"]["fuerza_disponible"] == ant["kpis"]["fuerza_disponible"]          # y sigue disponible
    p = client.get("/api/personal" + Q + "&q=ECHO").json()["items"][0]
    assert p["novedad"]["efecto"] == "ignora" and p["con_novedad"] is False and p["novedad"]["estado"] is None


def test_reglas_validan_entradas_y_permisos(client, env):
    assert client.put("/api/reglas/novedades", json={"cambios": [{"texto": "X", "efecto": "inventado"}]}).status_code == 422
    assert client.put("/api/reglas/novedades", json={"cambios": [{"texto": "X", "efecto": "excluye", "tipo": "NO_EXISTE"}]}).status_code == 422
    c = TestClient(env[0])
    t = c.post("/api/auth/login", json={"username": "consulta", "password": "consulta2026"}).json()["access_token"]
    assert c.get("/api/reglas/novedades", headers={"Authorization": f"Bearer {t}"}).status_code == 403


def test_verificacion_del_parte(client):
    v = {x["id"]: x for x in client.get("/api/reglas/verificacion" + Q).json()}
    assert v["suma"]["nivel"] == "ok" and v["dup"]["nivel"] == "ok" and v["disp"]["ok"]
    assert v["novs"]["ok"] is False and "NOVEDAD RARA" in v["novs"]["detalle"]
    assert v["grados"]["ok"] is False and "ZZ" in v["grados"]["detalle"]


# ------------------------------------------------ formaciones (pasar lista en vivo)
def test_formacion_flujo_completo(client):
    r = client.post("/api/formaciones", json={"nombre": "Formación sábado turno B", "fecha": "2026-10-01", "filtros": {"turno": ["B"]}})
    assert r.status_code == 200, r.text
    d = r.json(); fid = d["formacion"]["id"]
    # turno B: BRAVO (vacaciones vigentes), ECHO (administrativa -> disponible), HOTEL (novedad rara -> excluye)
    assert d["resumen"]["esperados"] == 1 and d["resumen"]["con_novedad"] == 2 and d["resumen"]["faltan"] == 1
    assert [p["origen"] for p in d["personas"]] == ["con_novedad", "esperado", "con_novedad"]   # en orden jerárquico MY, SI, PT
    assert d["partes"]["esperado"]["texto"] == "0-1-0-0-0" and d["partes"]["falta"]["texto"] == "0-1-0-0-0"
    # llega el esperado
    d = client.post(f"/api/formaciones/{fid}/marcar", json={"funcionario_id": "1005", "presente": True}).json()
    assert d["resumen"]["faltan"] == 0 and d["partes"]["presente"]["texto"] == "0-1-0-0-0" and d["partes"]["falta"]["total"] == 0
    # llega alguien CON novedad y alguien de otro turno (adicional)
    client.post(f"/api/formaciones/{fid}/marcar", json={"funcionario_id": "1002", "presente": True})
    d = client.post(f"/api/formaciones/{fid}/adicionar", json={"funcionario_id": "1001"}).json()
    assert d["resumen"]["presentes_con_novedad"] == 1 and d["resumen"]["adicionales"] == 1 and d["resumen"]["presentes_total"] == 3
    assert d["partes"]["presente"]["texto"] == "1-1-0-0-0" or d["partes"]["presente"]["valores"][:2] == [2, 1]
    # desmarcar
    d = client.post(f"/api/formaciones/{fid}/marcar", json={"funcionario_id": "1005", "presente": False}).json()
    assert d["resumen"]["faltan"] == 1
    # cerrada: no se puede marcar; reabrir sí
    assert client.post(f"/api/formaciones/{fid}/cerrar").json()["formacion"]["estado"] == "cerrada"
    assert client.post(f"/api/formaciones/{fid}/marcar", json={"funcionario_id": "1005", "presente": True}).status_code == 422
    client.post(f"/api/formaciones/{fid}/reabrir")
    assert client.post(f"/api/formaciones/{fid}/marcar", json={"funcionario_id": "1005", "presente": True}).status_code == 200
    # listado y exportación
    lst = client.get("/api/formaciones").json()
    assert lst[0]["esperados"] == 1 and lst[0]["presentes"] == 3
    x = client.get(f"/api/export/formacion/{fid}")
    (client.tmp / "fm.xlsx").write_bytes(x.content)
    ws = openpyxl.load_workbook(client.tmp / "fm.xlsx").active
    assert "Formación sábado turno B" in ws["A1"].value
    assert client.delete(f"/api/formaciones/{fid}").status_code == 200 and client.get(f"/api/formaciones/{fid}").status_code == 404


def test_formacion_evalua_novedades_a_la_fecha_de_la_formacion(client):
    # el 2026-11-01 las vacaciones de BRAVO ya terminaron (fin 26/10): pasa a esperado
    d = client.post("/api/formaciones", json={"nombre": "Noviembre", "fecha": "2026-11-01", "filtros": {"turno": ["B"]}}).json()
    assert d["resumen"]["esperados"] == 2 and d["resumen"]["con_novedad"] == 1


def test_formacion_validaciones_y_permisos(client, env):
    assert client.post("/api/formaciones", json={"nombre": "x", "fecha": "ayer", "filtros": {}}).status_code == 422
    assert client.post("/api/formaciones", json={"nombre": "x", "fecha": "2026-10-01", "filtros": {"turno": ["Z"]}}).status_code == 422
    assert client.post("/api/formaciones/999/marcar", json={"funcionario_id": "1"}).status_code == 404
    c = TestClient(env[0])
    t = c.post("/api/auth/login", json={"username": "consulta", "password": "consulta2026"}).json()["access_token"]
    h = {"Authorization": f"Bearer {t}"}
    assert c.get("/api/formaciones", headers=h).status_code == 200                      # puede ver
    assert c.post("/api/formaciones", json={"nombre": "x", "fecha": "2026-10-01"}, headers=h).status_code == 403


def test_health_acepta_get_y_head_sin_login(client):
    c = TestClient(client.app)
    assert c.get("/api/health").json() == {"status": "ok"}
    assert c.head("/api/health").status_code == 200          # monitores como UptimeRobot usan HEAD


def test_novedad_programada_no_cuenta_hasta_su_fecha_de_inicio(client):
    p = client.get("/api/personal" + Q + "&q=ALFA").json()["items"][0]
    r = client.put(f"/api/novedades/{p['id']}", json={"version": p["version"], "texto": "VACACIONES", "inicio": "2026-10-10", "dias": 5})
    assert r.status_code == 200
    antes = client.get("/api/personal" + Q + "&q=ALFA").json()["items"][0]            # corte 2026-10-01: aún no inicia
    assert antes["novedad"]["estado"] == "programada" and antes["novedad"]["dias_para_inicio"] == 9
    assert antes["disponible"] is True and antes["con_novedad"] is False
    assert client.get("/api/novedades?fecha=2026-10-01&estado=activas").json()["total"] == 6          # BRAVO, DELTA, ECHO, FOXTROT, GOLF, HOTEL: sin la programada ni la vencida
    assert client.get("/api/novedades?fecha=2026-10-01&estado=programada").json()["total"] == 1
    assert dash(client)["alertas"]["programadas"]["total"] == 1
    dia = client.get("/api/personal?fecha=2026-10-10&q=ALFA").json()["items"][0]             # el día que inicia ya excluye
    assert dia["novedad"]["estado"] == "por_vencer" and dia["disponible"] is False and dia["con_novedad"] is True
    fin = client.get("/api/personal?fecha=2026-10-16&q=ALFA").json()["items"][0]            # terminó el 15/10
    assert fin["novedad"]["estado"] == "vencida" and fin["disponible"] is True


# ------------------------------------------------ PRECISIÓN DE FECHAS: intervalo [inicio, presentación)
def _estado(client, fecha, q="ALFA"):
    p = client.get(f"/api/personal?fecha={fecha}&q={q}").json()["items"][0]
    return p["novedad"]["estado"], p["disponible"], p["con_novedad"], p["novedad"]


def test_bordes_de_fecha_inicio_ultimo_dia_y_presentacion(client):
    # vacaciones: inicio 10/10, 5 días -> último día 14/10, SE PRESENTA el 15/10
    p = client.get("/api/personal" + Q + "&q=ALFA").json()["items"][0]
    client.put(f"/api/novedades/{p['id']}", json={"version": p["version"], "texto": "VACACIONES", "inicio": "2026-10-10", "dias": 5})
    esperado = {
        "2026-10-09": ("programada", True, False),     # el día antes: aún no inicia
        "2026-10-10": ("por_vencer", False, True),     # primer día: ya excluye
        "2026-10-14": ("por_vencer", False, True),     # ÚLTIMO día de la novedad: sigue excluyendo
        "2026-10-15": ("vencida", True, False),        # día de PRESENTACIÓN: ya regresó, disponible
        "2026-10-16": ("vencida", True, False),
    }
    for fecha, (est, disp, con) in esperado.items():
        e, d, c, n = _estado(client, fecha)
        assert (e, d, c) == (est, disp, con), (fecha, e, d, c)
    n = _estado(client, "2026-10-12")[3]
    assert n["inicio"] == "2026-10-10" and n["fin"] == "2026-10-15" and n["ultimo_dia"] == "2026-10-14" and n["dias_restantes"] == 3


def test_novedad_de_un_dia(client):
    p = client.get("/api/personal" + Q + "&q=ALFA").json()["items"][0]
    client.put(f"/api/novedades/{p['id']}", json={"version": p["version"], "texto": "PERMISO", "inicio": "2026-10-20", "dias": 1})
    assert _estado(client, "2026-10-20")[:3] == ("por_vencer", False, True)    # solo ese día
    assert _estado(client, "2026-10-21")[:3] == ("vencida", True, False)


def test_vigencia_con_el_excel_del_cliente(client):
    # caso del Excel real: vacaciones 26/09 de 30 días -> presentación 26/10 (BRAVO en el fixture)
    assert _estado(client, "2026-10-25", "BRAVO")[1] is False       # 25/10 aún de vacaciones
    assert _estado(client, "2026-10-26", "BRAVO")[1] is True        # 26/10 se presenta


def test_la_edicion_responde_evaluada_en_la_fecha_de_corte_elegida(client):
    p = client.get("/api/personal" + Q + "&q=ALFA").json()["items"][0]
    r = client.put("/api/novedades/%s?fecha=2026-10-12" % p["id"], json={"version": p["version"], "texto": "PERMISO", "inicio": "2026-10-20", "dias": 2}).json()
    assert r["funcionario"]["novedad"]["estado"] == "programada" and r["funcionario"]["disponible"] is True      # el 12/10 aún no inicia


def test_hoy_usa_zona_horaria_de_colombia(monkeypatch):
    from datetime import datetime, timezone
    from app.core import clock
    class F(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 28, 2, 30, tzinfo=timezone.utc).astimezone(tz)   # 02:30 UTC = 21:30 del 27/11 en Bogotá
    monkeypatch.setattr(clock, "datetime", F)
    assert clock.hoy().isoformat() == "2026-11-27"


# ------------------------------------------------ FORMACIONES EN VIVO: se alimentan del personal y las novedades
def _pers(client, q):
    return client.get(f"/api/personal?fecha={HOY}&q={q}").json()["items"][0]


def _form_b(client):
    return client.post("/api/formaciones", json={"nombre": "Turno B", "fecha": HOY, "filtros": {"turno": ["B"]}}).json()["formacion"]["id"]


def test_formacion_se_actualiza_al_registrar_una_novedad_que_excluye(client):
    fid = _form_b(client)
    d = client.get(f"/api/formaciones/{fid}").json()
    assert d["resumen"]["esperados"] == 1 and d["resumen"]["faltan"] == 1                    # ECHO
    p = _pers(client, "ECHO")
    # el Oficial registra en Personal una novedad que SÍ excluye -> en la formación deja de esperarse
    client.put(f"/api/novedades/{p['id']}?fecha={HOY}", json={"version": p["version"], "texto": "INCAPACIDAD TOTAL", "inicio": HOY, "dias": 3})
    d = client.get(f"/api/formaciones/{fid}").json()
    assert d["resumen"]["esperados"] == 0 and d["resumen"]["faltan"] == 0 and d["resumen"]["con_novedad"] == 3
    echo = next(x for x in d["personas"] if x["nombre"] == "ECHO CINCO")
    assert echo["origen"] == "con_novedad" and echo["novedad"] == "INCAPACIDAD TOTAL"


def test_formacion_novedad_de_asistencia_no_saca_a_la_persona(client):
    fid = _form_b(client)
    p = _pers(client, "ECHO")
    client.put(f"/api/novedades/{p['id']}?fecha={HOY}", json={"version": p["version"], "texto": "LLEGADA TARDE", "inicio": HOY, "dias": 1})
    d = client.get(f"/api/formaciones/{fid}").json()
    assert d["resumen"]["esperados"] == 1 and d["resumen"]["faltan"] == 1                    # sigue esperado y faltando
    assert next(x for x in d["personas"] if x["nombre"] == "ECHO CINCO")["novedad"] == "LLEGADA TARDE"


def test_formacion_toma_cambios_de_turno_del_personal(client):
    fid = _form_b(client)
    p = _pers(client, "ALFA")                                                                # turno A
    client.patch(f"/api/personal/{p['id']}?fecha={HOY}", json={"version": p["version"], "cambios": {"T. DESCANSO": "B"}})
    assert client.get(f"/api/formaciones/{fid}").json()["resumen"]["esperados"] == 2          # ALFA entra solo
    client.post(f"/api/formaciones/{fid}/marcar", json={"funcionario_id": "1001", "presente": True})
    p = _pers(client, "ALFA")
    client.patch(f"/api/personal/{p['id']}?fecha={HOY}", json={"version": p["version"], "cambios": {"T. DESCANSO": "A"}})
    d = client.get(f"/api/formaciones/{fid}").json()                                         # ya no es del turno B pero llegó
    alfa = next(x for x in d["personas"] if x["nombre"] == "ALFA UNO")
    assert alfa["presente"] and alfa["origen"] == "adicional" and d["resumen"]["esperados"] == 1


def test_formacion_cerrada_queda_fija_y_al_reabrir_vuelve_a_ser_viva(client):
    fid = _form_b(client)
    client.post(f"/api/formaciones/{fid}/marcar", json={"funcionario_id": "1005", "presente": True})
    cerrada = client.post(f"/api/formaciones/{fid}/cerrar").json()
    assert cerrada["congelada"] is True and cerrada["resumen"]["presentes_esperados"] == 1
    p = _pers(client, "ECHO")
    client.put(f"/api/novedades/{p['id']}?fecha={HOY}", json={"version": p["version"], "texto": "INCAPACIDAD TOTAL", "inicio": HOY, "dias": 3})
    d = client.get(f"/api/formaciones/{fid}").json()
    assert d["congelada"] and d["resumen"]["esperados"] == 1                                  # el resultado cerrado no cambia
    d = client.post(f"/api/formaciones/{fid}/reabrir").json()
    assert d["congelada"] is False and d["resumen"]["esperados"] == 0                         # vuelve a leer el personal actual
    assert next(x for x in d["personas"] if x["nombre"] == "ECHO CINCO")["presente"] is True  # la marca de llegada se conserva


def test_novedad_que_inicia_el_dia_de_la_formacion_cuenta_ese_dia_y_no_antes(client):
    # permiso del 10 al 11/10 (2 días): la formación del 09/10 espera a ECHO; la del 10/10 no
    p = _pers(client, "ECHO")
    client.put(f"/api/novedades/{p['id']}?fecha={HOY}", json={"version": p["version"], "texto": "PERMISO", "inicio": "2026-10-10", "dias": 2})
    a = client.post("/api/formaciones", json={"nombre": "9/10", "fecha": "2026-10-09", "filtros": {"turno": ["B"]}}).json()
    b = client.post("/api/formaciones", json={"nombre": "10/10", "fecha": "2026-10-10", "filtros": {"turno": ["B"]}}).json()
    c = client.post("/api/formaciones", json={"nombre": "12/10", "fecha": "2026-10-12", "filtros": {"turno": ["B"]}}).json()
    assert [x["resumen"]["esperados"] for x in (a, b, c)] == [1, 0, 1]                         # 12/10 = día de presentación: regresó
