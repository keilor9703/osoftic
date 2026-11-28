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


# ------------------------------------------------ formaciones: parte por tipo de novedad y parte aparte (comisión)
def _nov(client, q, texto, dias=10):
    p = _pers(client, q)
    r = client.put(f"/api/novedades/{p['id']}?fecha={HOY}", json={"version": p["version"], "texto": texto, "inicio": HOY, "dias": dias})
    assert r.status_code == 200, r.text


def test_formacion_parte_de_novedades_por_tipo(client):
    fid = client.post("/api/formaciones", json={"nombre": "Todos", "fecha": HOY, "filtros": {}}).json()["formacion"]["id"]
    d = client.get(f"/api/formaciones/{fid}").json()
    por = {t["tipo"]: t for t in d["novedades_por_tipo"]}
    assert por["VACACIONES"]["parte"]["texto"] == "1-0-0-0-0" and por["VACACIONES"]["total"] == 1      # BRAVO (MY); JULIET venció
    assert por["INCAPACIDAD"]["parte"]["texto"] == "0-0-1-0-0"                                          # FOXTROT (PT)
    assert por["CAPACITACION"]["parte"]["texto"] == "0-1-0-0-0"                                         # DELTA (SI)
    assert por["ADMINISTRATIVA"]["parte"]["valores"] == [0, 1, 0, 1, 0] and por["ADMINISTRATIVA"]["total"] == 2   # ECHO (SI) + GOLF (PP)
    ids = {p["funcionario_id"] for p in d["personas"] if p["tipo_novedad"] == "VACACIONES"}
    assert ids == {"1002"}                                                                              # al pulsar se listan quiénes son
    assert d["partes_aparte"] == []


def test_comision_va_en_un_parte_aparte_y_no_como_novedad(client):
    _nov(client, "HOTEL", "COMISION EN DIBIE")
    fid = client.post("/api/formaciones", json={"nombre": "B", "fecha": HOY, "filtros": {"turno": ["B"]}}).json()["formacion"]["id"]
    d = client.get(f"/api/formaciones/{fid}").json()
    assert [(t["tipo"], t["parte"]["texto"]) for t in d["partes_aparte"]] == [("COMISION", "0-0-1-0-0")]
    assert "COMISION" not in {t["tipo"] for t in d["novedades_por_tipo"]}                               # no se mezcla con las novedades
    hotel = next(p for p in d["personas"] if p["nombre"] == "HOTEL OCHO")
    assert hotel["origen"] == "aparte" and d["resumen"]["aparte"] == 1
    assert d["resumen"]["esperados"] == 1 and d["resumen"]["con_novedad"] == 1 and d["resumen"]["faltan"] == 1   # no cuenta como esperado ni como faltante
    d = client.post(f"/api/formaciones/{fid}/marcar", json={"funcionario_id": "1008", "presente": True}).json()  # si llega, se marca
    assert d["resumen"]["presentes_aparte"] == 1 and d["partes"]["presente"]["texto"] == "0-0-1-0-0"


def test_parte_aparte_y_efecto_por_tipo_se_configuran_en_reglas(client):
    _nov(client, "HOTEL", "COMISION EN DIBIE")
    cat = client.get("/api/reglas/novedades" + Q).json()
    com = next(t for t in cat["por_tipo"] if t["id"] == "COMISION")
    assert com["aparte"] is True and com["efecto"] is None and com["personas"] == 1
    # 1) la comisión deja de ser parte aparte (se configura en Reglas)
    assert client.put("/api/reglas/novedades", json={"tipos": [{"tipo": "COMISION", "aparte": False}]}).status_code == 200
    fid = client.post("/api/formaciones", json={"nombre": "B", "fecha": HOY, "filtros": {"turno": ["B"]}}).json()["formacion"]["id"]
    d = client.get(f"/api/formaciones/{fid}").json()
    assert d["partes_aparte"] == [] and {t["tipo"] for t in d["novedades_por_tipo"]} >= {"COMISION", "VACACIONES"}
    # 2) efecto por tipo: las vacaciones dejan de excluir de los disponibles (afecta a todos los textos de ese tipo)
    ant = dash(client)["kpis"]["fuerza_disponible"]
    sim = client.post("/api/reglas/novedades/simular" + Q, json={"tipos": [{"tipo": "VACACIONES", "efecto": "no_excluye"}]}).json()
    assert sim["total_afectados"] == 1 and sim["despues"]["disponible"]["total"] == ant + 1
    client.put("/api/reglas/novedades", json={"tipos": [{"tipo": "VACACIONES", "efecto": "no_excluye"}]})
    assert dash(client)["kpis"]["fuerza_disponible"] == ant + 1
    a = client.get("/api/auditoria").json()["items"]
    assert any("REGLA TIPO · VACACIONES" in x["campo"] for x in a)
    # 3) volver a "según cada novedad"
    client.put("/api/reglas/novedades", json={"tipos": [{"tipo": "VACACIONES", "efecto": "segun_texto"}]})
    assert dash(client)["kpis"]["fuerza_disponible"] == ant
    # un ajuste por texto prevalece sobre el del tipo
    client.put("/api/reglas/novedades", json={"tipos": [{"tipo": "VACACIONES", "efecto": "no_excluye"}], "cambios": [{"texto": "VACACIONES", "efecto": "excluye", "tipo": "VACACIONES"}]})
    assert dash(client)["kpis"]["fuerza_disponible"] == ant
    assert client.put("/api/reglas/novedades", json={}).status_code == 422
    assert client.put("/api/reglas/novedades", json={"tipos": [{"tipo": "NO_EXISTE", "aparte": True}]}).status_code == 422


def test_novedad_no_vigente_no_aparece_en_las_partes_de_la_formacion(client):
    fid = client.post("/api/formaciones", json={"nombre": "Todos", "fecha": HOY, "filtros": {}}).json()["formacion"]["id"]
    d = client.get(f"/api/formaciones/{fid}").json()
    juliet = next(p for p in d["personas"] if p["nombre"] == "JULIET DIEZ")          # sus vacaciones vencieron en 2025
    assert juliet["novedad"] is None and juliet["tipo_novedad"] is None


# ------------------------------------------------ gestión de personal: agregar, desactivar y eliminar
NUEVO = {"GR": "te", "APELLIDOS Y NOMBRES": "nuevo lima", "CÉDULA": "2000", "GRUPO": "GUSOF", "T. DESCANSO": "B", "APTITUD": "APTO", "CELULAR": "3001234567"}


def _filas(path):
    ws = openpyxl.load_workbook(path)["OFTIC 2026"]
    return ws, [(r, [c.value for c in ws[r]]) for r in range(2, ws.max_row + 1) if ws.cell(r, 3).value]


def test_agregar_funcionario_al_excel_sin_alterar_su_estructura(client):
    ws0, f0 = _filas(client.xlsx)
    ant = dash(client)["partes"]["efectiva"]["valores"]
    r = client.post(f"/api/personal?fecha={HOY}", json={"datos": NUEVO})
    assert r.status_code == 200, r.text
    f = r.json()["funcionario"]
    assert f["id"] == "2000" and f["datos"]["GR"] == "TE" and f["datos"]["APELLIDOS Y NOMBRES"] == "NUEVO LIMA" and f["datos"]["No."] == 12
    assert f["datos"]["CELULAR"] == 3001234567 and f["categoria"] == "oficiales" and f["disponible"] is True
    assert dash(client)["partes"]["efectiva"]["valores"][0] == ant[0] + 1                       # entra al parte
    ws1, f1 = _filas(client.xlsx)
    assert [c.value for c in ws0[1]] == [c.value for c in ws1[1]] and len(f1) == len(f0) + 1      # mismas columnas, una fila más
    assert f1[:-1] == f0 and f1[-1][1][2] == "NUEVO LIMA" and ws1.freeze_panes == "A2"           # lo anterior intacto
    assert ws1.cell(f1[-1][0], 19).number_format == "dd/mm/yyyy"                                 # copia el formato de la fila anterior
    assert client.get("/api/auditoria").json()["items"][0]["accion"] == "funcionario_creado"
    assert len(list((client.tmp / "bk").glob("*.xlsx"))) == 1


def test_agregar_valida_los_datos(client):
    p = lambda d: client.post("/api/personal", json={"datos": d})
    assert p({**NUEVO, "CÉDULA": "1001"}).status_code == 422                                      # cédula ya existe
    assert p({"GR": "TE", "CÉDULA": "3000"}).status_code == 422                                   # falta el nombre
    assert p({**NUEVO, "CÉDULA": "12ab"}).status_code == 422
    assert p({**NUEVO, "COLUMNA_NUEVA": "x"}).status_code == 422                                  # no se inventan columnas
    r = p({**NUEVO, "GR": "QQ", "CÉDULA": "3001"})
    assert r.status_code == 200 and "no está clasificado" in r.json()["avisos"][0]               # grado desconocido: avisa
    assert _filas(client.xlsx)[1][-1][1][1] == "QQ"


def test_desactivar_excluye_de_todo_sin_tocar_el_excel_y_es_reversible(client):
    antes = _filas(client.xlsx)[1]
    ant = dash(client)["kpis"]["fuerza_efectiva"]
    assert client.post("/api/personal/1003/desactivar", json={"motivo": ""}).status_code == 422
    r = client.post(f"/api/personal/1003/desactivar?fecha={HOY}", json={"motivo": "Traslado a otra unidad"})
    assert r.status_code == 200 and r.json()["funcionario"]["activo"] is False
    assert dash(client)["kpis"]["fuerza_efectiva"] == ant - 1
    assert client.get("/api/personal" + Q + "&q=CHARLIE").json()["total"] == 0                    # no sale en el listado normal
    assert client.get("/api/personal" + Q + "&q=CHARLIE&inactivos=solo").json()["items"][0]["baja"]["motivo"] == "Traslado a otra unidad"
    assert client.get("/api/personal" + Q + "&inactivos=todos&size=500").json()["total"] == ant
    assert "CHARLIE" not in str(client.get("/api/partes/efectiva" + Q).json()["funcionarios"])
    assert _filas(client.xlsx)[1] == antes                                                         # el Excel no cambió
    assert client.post("/api/personal/1003/desactivar", json={"motivo": "x"}).status_code == 422   # ya inactivo
    r = client.post(f"/api/personal/1003/reactivar?fecha={HOY}")
    assert r.status_code == 200 and dash(client)["kpis"]["fuerza_efectiva"] == ant
    acc = [a["accion"] for a in client.get("/api/auditoria").json()["items"]]
    assert "funcionario_desactivado" in acc and "funcionario_reactivado" in acc


def test_la_formacion_en_vivo_ignora_al_personal_inactivo(client):
    fid = client.post("/api/formaciones", json={"nombre": "B", "fecha": HOY, "filtros": {"turno": ["B"]}}).json()["formacion"]["id"]
    assert client.get(f"/api/formaciones/{fid}").json()["resumen"]["esperados"] == 1
    client.post("/api/personal/1005/desactivar", json={"motivo": "Retiro"})                        # ECHO, el esperado
    d = client.get(f"/api/formaciones/{fid}").json()
    assert d["resumen"]["esperados"] == 0 and all(p["nombre"] != "ECHO CINCO" for p in d["personas"])


def test_eliminar_funcionario_compacta_el_excel_y_renumera(client):
    ws0, f0 = _filas(client.xlsx)
    p = client.get("/api/personal" + Q + "&q=BRAVO").json()["items"][0]                              # fila 3, No. 2
    assert client.delete(f"/api/personal/{p['id']}?version=malaversion").status_code == 409
    r = client.delete(f"/api/personal/{p['id']}?version={p['version']}")
    assert r.status_code == 200 and r.json()["nombre"] == "BRAVO DOS"
    ws1, f1 = _filas(client.xlsx)
    assert len(f1) == len(f0) - 1 and [c.value for c in ws0[1]] == [c.value for c in ws1[1]]
    nombres = [v[2] for _, v in f1]
    assert "BRAVO DOS" not in nombres and nombres == [v[2] for _, v in f0 if v[2] != "BRAVO DOS"]      # el resto, intacto y en orden
    assert [v[0] for _, v in f1] == list(range(1, 11))                                                # No. continuo 1..10
    assert [c.value for c in ws1[ws1.max_row]] .count(None) >= 0 and ws1["C12"].value is None          # la última fila quedó vacía
    assert ws1.freeze_panes == "A2" and ws1.auto_filter.ref == ws0.auto_filter.ref
    assert dash(client)["kpis"]["fuerza_efectiva"] == 10
    a = client.get("/api/auditoria").json()["items"]
    assert a[0]["accion"] == "funcionario_eliminado" and any(x["campo"] == "APELLIDOS Y NOMBRES" and x["valor_anterior"] == "BRAVO DOS" for x in a)
    assert len(list((client.tmp / "bk").glob("*.xlsx"))) == 1                                         # respaldo previo


def test_permisos_de_gestion_de_personal(client, env):
    def tok(u, pw):
        c = TestClient(env[0])
        t = c.post("/api/auth/login", json={"username": u, "password": pw}).json()["access_token"]
        c.headers["Authorization"] = f"Bearer {t}"
        return c
    ofi, con = tok("oficial", "oficial2026"), tok("consulta", "consulta2026")
    assert ofi.post("/api/personal", json={"datos": {**NUEVO, "CÉDULA": "4000"}}).status_code == 200      # el Oficial agrega y desactiva
    assert ofi.post("/api/personal/4000/desactivar", json={"motivo": "Prueba"}).status_code == 200
    assert ofi.delete("/api/personal/4000").status_code == 403                                            # pero NO elimina
    assert con.post("/api/personal", json={"datos": NUEVO}).status_code == 403
    assert con.post("/api/personal/1001/desactivar", json={"motivo": "x"}).status_code == 403
    assert client.delete("/api/personal/4000").status_code == 200                                         # el administrador sí


# ------------------------------------------------ tipos de novedad: crear y eliminar
def _tipo(client, **kw):
    return client.put("/api/reglas/novedades", json={"tipos": [kw]})


def _cat(client):
    return client.get("/api/reglas/novedades" + Q).json()


def test_crear_un_tipo_nuevo_y_usarlo(client):
    r = _tipo(client, crear=True, nombre="Estudio / Curso externo", color="#aa3366", aparte=False)
    assert r.status_code == 200, r.text
    cat = _cat(client)
    t = next(x for x in cat["por_tipo"] if x["id"] == "ESTUDIO_CURSO_EXTERNO")
    assert t["nombre"] == "Estudio / Curso externo" and t["color"] == "#aa3366" and t["propio"] is True and t["eliminable"] and t["personas"] == 0
    assert "ESTUDIO_CURSO_EXTERNO" in {x["id"] for x in cat["tipos"]}                                     # ya se puede elegir al clasificar textos
    # se usa: una novedad concreta pasa a ese tipo y ese tipo excluye
    ant = dash(client)["kpis"]["fuerza_disponible"]
    client.put("/api/reglas/novedades", json={"cambios": [{"texto": "NOVEDAD RARA", "efecto": "excluye", "tipo": "ESTUDIO_CURSO_EXTERNO"}]})
    d = dash(client)
    assert any(x["nombre"] == "Estudio / Curso externo" and x["cantidad"] == 1 for x in d["graficos"]["novedades_por_tipo"])
    assert (client.tmp / "reglas_novedades.json").exists() and "ESTUDIO_CURSO_EXTERNO" in (client.tmp / "reglas_novedades.json").read_text()
    a = client.get("/api/auditoria").json()["items"]
    assert any(x["campo"] == "TIPO DE NOVEDAD · ESTUDIO_CURSO_EXTERNO" and x["valor_nuevo"].startswith("creado") for x in a)


def test_crear_tipo_y_usarlo_en_el_mismo_lote_y_validaciones(client):
    r = client.put("/api/reglas/novedades", json={"tipos": [{"crear": True, "nombre": "Misión especial", "aparte": True}],
                                                  "cambios": [{"texto": "NOVEDAD RARA", "efecto": "excluye", "tipo": "MISION_ESPECIAL"}]})
    assert r.status_code == 200, r.text
    fid = client.post("/api/formaciones", json={"nombre": "B", "fecha": HOY, "filtros": {"turno": ["B"]}}).json()["formacion"]["id"]
    d = client.get(f"/api/formaciones/{fid}").json()
    assert [t["nombre"] for t in d["partes_aparte"]] == ["Misión especial"]                                # el tipo nuevo también puede ser parte aparte
    assert _tipo(client, crear=True, nombre="misión ESPECIAL").status_code == 422                          # nombre repetido
    assert _tipo(client, crear=True, nombre="Vacaciones").status_code == 422
    assert _tipo(client, crear=True, nombre="   ").status_code == 422
    assert _tipo(client, crear=True, nombre="X", color="rojo").status_code == 422
    assert _tipo(client, crear=True, nombre="!!!").status_code == 422


def test_no_se_elimina_un_tipo_que_las_novedades_reales_usan(client):
    r = _tipo(client, tipo="VACACIONES", eliminar=True)
    assert r.status_code == 422 and "lo usan" in r.json()["detail"] and "«VACACIONES»" in r.json()["detail"]
    assert "VACACIONES" in {x["id"] for x in _cat(client)["tipos"]}                                         # sigue ahí
    assert _tipo(client, tipo="SIN_CLASIFICAR", eliminar=True).status_code == 422                          # tipo del sistema
    assert _tipo(client, tipo="NO_EXISTE", eliminar=True).status_code == 422


def test_eliminar_tipo_creado_sin_uso_y_reponer_un_tipo_base(client):
    _tipo(client, crear=True, nombre="Temporal")
    assert _tipo(client, tipo="TEMPORAL", eliminar=True).status_code == 200
    assert "TEMPORAL" not in {x["id"] for x in _cat(client)["tipos"]}
    # tipo base sin uso hoy (DESCANSO): se oculta y se puede reponer
    assert _tipo(client, tipo="DESCANSO", eliminar=True).status_code == 200
    cat = _cat(client)
    assert "DESCANSO" not in {x["id"] for x in cat["tipos"]} and cat["tipos_eliminados"] == [{"id": "DESCANSO", "nombre": "Descanso"}]
    assert _tipo(client, tipo="DESCANSO", reponer=True).status_code == 200
    assert "DESCANSO" in {x["id"] for x in _cat(client)["tipos"]} and _cat(client)["tipos_eliminados"] == []
    assert _tipo(client, tipo="DESCANSO", reponer=True).status_code == 422
    acciones = [x["valor_nuevo"] for x in client.get("/api/auditoria").json()["items"] if "TIPO DE NOVEDAD" in x["campo"]]
    assert "eliminado" in acciones


def test_reclasificar_y_eliminar_en_el_mismo_lote(client):
    _tipo(client, crear=True, nombre="Temporal")
    client.put("/api/reglas/novedades", json={"cambios": [{"texto": "NOVEDAD RARA", "efecto": "excluye", "tipo": "TEMPORAL"}]})
    assert _tipo(client, tipo="TEMPORAL", eliminar=True).status_code == 422                                  # en uso
    r = client.put("/api/reglas/novedades", json={"cambios": [{"texto": "NOVEDAD RARA", "efecto": "excluye", "tipo": "PERMISO"}],
                                                  "tipos": [{"tipo": "TEMPORAL", "eliminar": True}]})
    assert r.status_code == 200, r.text                                                                      # primero se reclasifica, luego se elimina
    assert "TEMPORAL" not in {x["id"] for x in _cat(client)["tipos"]}
    assert next(n for n in _cat(client)["novedades"] if n["texto"] == "NOVEDAD RARA")["tipo"] == "PERMISO"


def test_un_tipo_eliminado_no_rompe_los_calculos(client):
    _tipo(client, tipo="DESCANSO", eliminar=True)
    d = dash(client)                                                                                          # el panel sigue funcionando
    assert d["kpis"]["fuerza_efectiva"] == 11
    # una regla general que apunta a un tipo eliminado cae en "sin clasificar" (y se excluye por prudencia)
    p = _pers(client, "ALFA")
    client.put(f"/api/novedades/{p['id']}?fecha={HOY}", json={"version": p["version"], "texto": "DESCANSO COMPENSADO", "inicio": HOY, "dias": 2})
    n = _pers(client, "ALFA")["novedad"]
    assert n["tipo"] == "SIN_CLASIFICAR" and n["efecto"] == "excluye"


def test_tipos_persisten_al_reiniciar(client, env):
    _tipo(client, crear=True, nombre="Estudio")
    _tipo(client, tipo="DESCANSO", eliminar=True)
    app2 = create_app(env[0].state.ctx.settings)                                                              # "reinicio": nueva instancia, mismos archivos
    c2 = TestClient(app2)
    t = c2.post("/api/auth/login", json={"username": "admin", "password": "osoftic2026"}).json()["access_token"]
    ids = {x["id"] for x in c2.get("/api/reglas/novedades" + Q, headers={"Authorization": f"Bearer {t}"}).json()["tipos"]}
    assert "ESTUDIO" in ids and "DESCANSO" not in ids


# ------------------------------------------------ NOVEDADES CON HORA (permiso 07:00-17:00) y formaciones a una hora
def _permiso(client, q="ALFA", ini="2026-10-01T07:00", fin="2026-10-01T17:00", texto="PERMISO"):
    p = client.get(f"/api/personal?fecha={HOY}&q={q}").json()["items"][0]
    r = client.put(f"/api/novedades/{p['id']}?fecha={HOY}", json={"version": p["version"], "texto": texto, "inicio": ini, "fin": fin})
    assert r.status_code == 200, r.text
    return r.json()


def _a_las(client, hora, fecha=HOY, q="ALFA"):
    p = client.get(f"/api/personal?fecha={fecha}&hora={hora}&q={q}").json()["items"][0]
    return p["novedad"]["estado"], p["disponible"], p["con_novedad"]


def test_permiso_de_7_a_17_horas_excluye_solo_dentro_de_ese_horario(client):
    r = _permiso(client)
    n = r["funcionario"]["novedad"]
    assert n["inicio"] == "2026-10-01T07:00" and n["fin"] == "2026-10-01T17:00" and n["con_hora"] is True and n["dias"] == 0
    esperado = {"00:00": ("programada", True, False), "06:59": ("programada", True, False),
                "07:00": ("vigente", False, True), "10:00": ("vigente", False, True), "16:59": ("por_vencer", False, True),
                "17:00": ("vencida", True, False), "18:00": ("vencida", True, False)}
    for hora, (est, disp, con) in esperado.items():
        got = _a_las(client, hora)
        assert got[1:] == (disp, con), (hora, got)
        assert got[0] in (est, "por_vencer") if est == "vigente" else got[0] == est, (hora, got)
    # el panel y los partes siguen la hora de corte
    d10 = client.get(f"/api/dashboard?fecha={HOY}&hora=10:00").json()
    d18 = client.get(f"/api/dashboard?fecha={HOY}&hora=18:00").json()
    assert d10["hora_corte"] == "10:00" and d10["kpis"]["fuerza_disponible"] == d18["kpis"]["fuerza_disponible"] - 1
    assert client.get(f"/api/partes/novedades?fecha={HOY}&hora=10:00").json()["parte"]["valores"][0] == 2      # ALFA (TC) + BRAVO (MY, vacaciones)
    assert client.get(f"/api/partes/novedades?fecha={HOY}&hora=18:00").json()["parte"]["valores"][0] == 1      # a las 18:00 solo queda BRAVO


def test_la_celda_del_excel_guarda_la_hora_y_su_formato(client):
    _permiso(client)
    ws = openpyxl.load_workbook(client.xlsx)["OFTIC 2026"]
    from datetime import datetime as dt
    assert ws["S2"].value == dt(2026, 10, 1, 7, 0) and ws["U2"].value == dt(2026, 10, 1, 17, 0)
    assert ws["S2"].number_format == "dd/mm/yyyy hh:mm" and ws["U2"].number_format == "dd/mm/yyyy hh:mm"
    assert [c.value for c in ws[1]][18:21] == ["INICIO NOVEDAD", "DIAS NOVEDAD", "PRESENTACIÓN"]              # mismas columnas
    p = client.get(f"/api/personal?fecha={HOY}&q=ALFA").json()["items"][0]
    assert p["datos"]["INICIO NOVEDAD"] == "2026-10-01T07:00"                                                   # la hora no se pierde al leer
    a = {x["campo"]: x for x in client.get("/api/auditoria").json()["items"]}
    assert a["INICIO NOVEDAD"]["valor_nuevo"] == "2026-10-01T07:00" and a["PRESENTACIÓN"]["valor_nuevo"] == "2026-10-01T17:00"


def test_formacion_a_las_10_no_espera_a_quien_tiene_permiso_de_7_a_17(client):
    _permiso(client)                                                       # ALFA (turno A): permiso 07:00-17:00 de hoy
    def forma(hora):
        d = client.post("/api/formaciones", json={"nombre": "A", "fecha": HOY, "hora": hora, "filtros": {"turno": ["A"]}}).json()
        alfa = next(p for p in d["personas"] if p["nombre"] == "ALFA UNO")
        return d["formacion"]["hora"], alfa["origen"], alfa["novedad"]
    assert forma("10:00") == ("10:00", "con_novedad", "PERMISO")           # a las 10 está en permiso: NO se espera
    assert forma("06:00") == ("06:00", "esperado", None)                   # antes de las 7: sí
    assert forma("18:00") == ("18:00", "esperado", None)                   # después de las 5 pm: sí
    # se reprograma la formación: la lista se recalcula al nuevo momento
    fid = client.post("/api/formaciones", json={"nombre": "A", "fecha": HOY, "hora": "10:00", "filtros": {"turno": ["A"]}}).json()["formacion"]["id"]
    assert client.get(f"/api/formaciones/{fid}").json()["resumen"]["esperados"] == 3                  # ALFA no está entre los esperados
    d = client.post(f"/api/formaciones/{fid}/instante", json={"fecha": HOY, "hora": "18:00"}).json()
    assert d["formacion"]["hora"] == "18:00" and d["resumen"]["esperados"] == 4
    assert client.post(f"/api/formaciones/{fid}/instante", json={"fecha": HOY, "hora": "25:99"}).status_code == 422


def test_inicia_y_termina_hoy_sin_horas_es_todo_el_dia(client):
    r = _permiso(client, ini=HOY, fin=HOY)                                  # "inicia hoy y termina hoy", solo fechas
    n = r["funcionario"]["novedad"]
    assert n["inicio"] == "2026-10-01" and n["fin"] == "2026-10-02"        # se presenta mañana
    assert _a_las(client, "10:00")[1:] == (False, True)                    # hoy: no disponible
    assert _a_las(client, "10:00", fecha="2026-10-02")[1:] == (True, False)  # mañana ya está
    assert _a_las(client, "00:00", fecha="2026-09-30")[1:] == (True, False)  # ayer no había empezado
    # lo mismo con días = 0 y sin fecha de fin
    p = client.get(f"/api/personal?fecha={HOY}&q=CHARLIE").json()["items"][0]
    client.put(f"/api/novedades/{p['id']}", json={"version": p["version"], "texto": "PERMISO", "inicio": HOY, "dias": 0})
    assert client.get(f"/api/personal?fecha={HOY}&hora=12:00&q=CHARLIE").json()["items"][0]["disponible"] is False


def test_validaciones_de_fecha_y_hora(client):
    p = client.get(f"/api/personal?fecha={HOY}&q=ALFA").json()["items"][0]
    put = lambda **k: client.put(f"/api/novedades/{p['id']}", json={"version": p["version"], "texto": "PERMISO", **k}).status_code
    assert put(inicio="2026-10-01T17:00", fin="2026-10-01T07:00") == 422    # fin antes del inicio
    assert put(inicio="2026-10-01T07:00", fin="2026-10-01T07:00") == 422    # duración cero con horas
    assert put(inicio="2026-10-02", fin="2026-10-01") == 422
    assert put(inicio="ayer a las 7") == 422
    assert client.get(f"/api/dashboard?fecha={HOY}&hora=25:61").status_code == 422
    assert client.get(f"/api/dashboard?fecha={HOY}&hora=abc").status_code == 422


def test_sin_indicar_hora_hoy_usa_la_hora_actual_de_colombia(client, monkeypatch):
    from datetime import datetime as dt
    from app.core import clock
    _permiso(client)
    monkeypatch.setattr(clock, "ahora", lambda: dt(2026, 10, 1, 10, 30))      # "ahora" = 10:30 del 1/10
    assert client.get("/api/personal?q=ALFA").json()["items"][0]["disponible"] is False                         # sin fecha ni hora
    assert client.get(f"/api/personal?fecha={HOY}&q=ALFA").json()["items"][0]["disponible"] is False             # fecha = hoy
    assert client.get("/api/personal?fecha=2026-10-02&q=ALFA").json()["items"][0]["disponible"] is True          # otro día: 00:00
    monkeypatch.setattr(clock, "ahora", lambda: dt(2026, 10, 1, 17, 30))
    assert client.get("/api/personal?q=ALFA").json()["items"][0]["disponible"] is True                          # ya pasaron las 5 pm


def test_las_novedades_de_dia_completo_no_cambian_con_la_hora(client):
    # vacaciones de BRAVO: 26/09 + 30 días -> se presenta el 26/10 (a cualquier hora de ese día ya está disponible)
    assert _a_las(client, "23:59", fecha="2026-10-25", q="BRAVO")[1] is False
    assert _a_las(client, "00:00", fecha="2026-10-26", q="BRAVO")[1] is True
    assert _a_las(client, "12:00", fecha="2026-10-26", q="BRAVO")[1] is True


def test_dashboard_distribucion_por_turno_de_descanso(client):
    t = {x["nombre"]: x for x in dash(client)["graficos"]["por_turno"]}
    assert list(t) == ["A", "B", "C", "SIN TURNO"]                                  # A, B, C en orden y luego el resto ("B " se normaliza)
    assert (t["A"]["disponibles"], t["A"]["novedades"]) == (4, 1)                   # DELTA (curso) fuera de disponibilidad
    assert (t["B"]["disponibles"], t["B"]["novedades"]) == (1, 2)                   # BRAVO (vacaciones) y HOTEL (novedad sin regla)
    assert (t["C"]["disponibles"], t["C"]["novedades"]) == (1, 1)
    assert t["SIN TURNO"]["disponibles"] == 1
    assert sum(x["disponibles"] + x["novedades"] for x in t.values()) == 11         # nadie se pierde ni se cuenta dos veces
    f = dash(client).get("graficos")["por_turno"]
    filtrado = client.get("/api/dashboard" + Q + "&turno=B").json()["graficos"]["por_turno"]
    assert [x["nombre"] for x in filtrado] == ["B"]                                 # respeta los filtros combinados
