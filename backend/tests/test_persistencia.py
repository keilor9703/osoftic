"""Persistencia externa: restaurar al arrancar y subir cambios. Se prueba contra un GitHub simulado."""
import base64
import json
import re
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.core.config import ROOT, Settings
from app.core.persistence import GitHubStore, Item, Syncer
from app.main import create_app
from tests.conftest import build_xlsx


class FakeGitHub:
    """Implementa lo mínimo de la API de contenidos de GitHub (con la exigencia de sha al actualizar)."""
    def __init__(self, privado=True, push=True, rama="main", fallos_put=0):
        self.privado, self.archivos, self.commits, self.sha_n = privado, {}, 0, 0
        self.push, self.rama, self.fallos_put = push, rama, fallos_put
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): ...
            def _send(self, code, body=b"", ctype="application/json"):
                self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            def _auth(self):
                if self.headers.get("Authorization") != "Bearer tok":
                    self._send(401, b"{}"); return False
                return True
            def do_GET(self):
                if not self._auth(): return
                if re.fullmatch(r"/repos/o/r", self.path):
                    return self._send(200, json.dumps({"private": outer.privado, "default_branch": outer.rama, "permissions": {"push": outer.push}}).encode())
                m = re.fullmatch(r"/repos/o/r/branches/(.+)", self.path)
                if m:
                    return self._send(200 if m.group(1) == outer.rama else 404, b"{}")
                m = re.match(r"/repos/o/r/contents/(.+?)\?ref=" + outer.rama, self.path)
                if not m: return self._send(404, b"{}")
                f = outer.archivos.get(m.group(1))
                if not f: return self._send(404, b"{}")
                if "raw" in self.headers.get("Accept", ""):
                    return self._send(200, f["data"], "application/octet-stream")
                self._send(200, json.dumps({"sha": f["sha"]}).encode())
            def do_PUT(self):
                if not self._auth(): return
                if outer.fallos_put > 0:
                    outer.fallos_put -= 1
                    return self._send(500, b'{"message":"boom"}')
                m = re.match(r"/repos/o/r/contents/(.+)", self.path)
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                path = m.group(1); actual = outer.archivos.get(path)
                if actual and body.get("sha") != actual["sha"]:
                    return self._send(422, b'{"message":"sha does not match"}')
                outer.sha_n += 1; outer.commits += 1
                outer.archivos[path] = {"data": base64.b64decode(body["content"]), "sha": f"sha{outer.sha_n}"}
                self._send(201 if not actual else 200, json.dumps({"content": {"sha": f"sha{outer.sha_n}"}}).encode())
        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def datos(self, nombre):
        f = self.archivos.get("datos/" + nombre)
        return f["data"] if f else None


@pytest.fixture()
def gh():
    g = FakeGitHub()
    yield g
    g.srv.shutdown()


def store(gh, token="tok", repo="o/r", branch=None):
    return GitHubStore(token, repo, branch, "datos", gh.url)


def settings(tmp, gh):
    return Settings(excel_path=tmp / "data" / "OFTIC.xlsx", backup_dir=tmp / "bk", audit_db=tmp / "data" / "audit.db",
                    reglas_path=ROOT / "backend/config/reglas.yaml", jwt_secret="test-secret-0123456789abcdef0123",
                    github_token="tok", github_repo="o/r", github_api=gh.url, sync_interval=0.2)


def login(app):
    c = TestClient(app)
    t = c.post("/api/auth/login", json={"username": "admin", "password": "osoftic2026"}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {t}"
    return c


def test_cliente_github_sube_lee_y_actualiza_con_sha(gh):
    s = store(gh)
    s.verificar()
    s.put("a.bin", b"uno", "m1")
    s.put("a.bin", b"dos", "m2")                       # actualización: exige el sha vigente
    assert s.get("a.bin") == b"dos" and gh.commits == 2 and s.get("no-existe") is None
    otro = store(gh); otro.put("a.bin", b"tres", "m3")  # cliente nuevo (sin sha en memoria) consulta el sha y actualiza
    assert gh.datos("a.bin") == b"tres"
    with pytest.raises(RuntimeError, match="rechazó el token"):
        store(gh, "malo").verificar()


def test_rechaza_repositorio_publico(gh):
    gh.privado = False
    with pytest.raises(RuntimeError, match="PÚBLICO"):
        store(gh).verificar()
    sy = Syncer(store(gh), [], 1); sy.restaurar()
    assert sy.activa is False and "PÚBLICO" in sy.error


def test_sincroniza_solo_lo_que_cambia_y_restaura_lo_que_falta(gh, tmp_path):
    a = tmp_path / "a.txt"; a.write_text("hola")
    db = tmp_path / "x.db"
    c = sqlite3.connect(db); c.execute("create table t(v)"); c.execute("insert into t values ('dato')"); c.commit(); c.close()
    items = [Item("a.txt", a), Item("x.db", db, sqlite=True)]
    sy = Syncer(store(gh), items); sy.restaurar()
    assert sy.sincronizar() == 2 and gh.commits == 2
    assert sy.sincronizar() == 0 and gh.commits == 2                    # sin cambios: no hay commits nuevos
    a.write_text("hola 2")
    assert sy.sincronizar() == 1 and gh.datos("a.txt") == b"hola 2"
    # instancia nueva con disco vacío (reinicio de Render): restaura todo
    nuevo = tmp_path / "nuevo"; nuevo.mkdir()
    sy2 = Syncer(store(gh), [Item("a.txt", nuevo / "a.txt"), Item("x.db", nuevo / "x.db", sqlite=True)]); sy2.restaurar()
    assert (nuevo / "a.txt").read_text() == "hola 2" and sorted(sy2.restaurados) == ["a.txt", "x.db"]
    assert sqlite3.connect(nuevo / "x.db").execute("select v from t").fetchone() == ("dato",)
    assert sy2.sincronizar() == 0                                       # lo restaurado no se vuelve a subir


def test_no_pisa_lo_local_con_lo_remoto(gh, tmp_path):
    gh.archivos["datos/a.txt"] = {"data": b"remoto", "sha": "s0"}
    a = tmp_path / "a.txt"; a.write_text("local")
    sy = Syncer(store(gh), [Item("a.txt", a)]); sy.restaurar()
    assert a.read_text() == "local" and sy.restaurados == []


def test_diagnosticos_accionables(gh):
    with pytest.raises(RuntimeError, match="usuario/repositorio"):
        store(gh, repo="o/mal-escrito").verificar()                          # 404: nombre mal o token sin acceso
    gh.push = False
    with pytest.raises(RuntimeError, match="solo puede LEER"):
        store(gh).verificar()
    gh.push = True
    with pytest.raises(RuntimeError, match="no existe en o/r"):
        store(gh, branch="otra").verificar()
    gh.rama = "master"                                                        # repo cuya rama principal no es 'main'
    s = store(gh); s.verificar(); s.put("x", b"1", "m")
    assert s.branch == "master" and gh.datos("x") == b"1"                     # la detecta sola


def test_si_el_respaldo_falla_al_arrancar_no_sube_nada_y_lo_dice(gh, tmp_path):
    a = tmp_path / "a.txt"; a.write_text("datos nuevos")
    sy = Syncer(store(gh, repo="o/mal"), [Item("a.txt", a)]); sy.restaurar()
    assert sy.activa is False and "usuario/repositorio" in sy.error and "reinicie" in sy.error
    assert sy.sincronizar() == 0 and gh.commits == 0                          # no pisa el repositorio con datos vacíos o nuevos


def test_fallo_transitorio_durante_el_uso_se_reintenta(gh, tmp_path):
    a = tmp_path / "a.txt"; a.write_text("x")
    sy = Syncer(store(gh), [Item("a.txt", a)]); sy.restaurar()
    gh.fallos_put = 1                                                         # GitHub falla una vez
    assert sy.sincronizar() == 0 and sy.error and sy.activa
    assert sy.sincronizar() == 1 and sy.error is None and gh.datos("a.txt") == b"x"


def test_escenario_real_subo_el_excel_render_se_reinicia_y_no_hay_que_volver_a_subirlo(gh, tmp_path):
    # --- instancia 1: se sube el Excel desde la app, se edita y se registra una regla
    d1 = tmp_path / "i1"; d1.mkdir()
    app1 = create_app(settings(d1, gh)); c1 = login(app1)
    xl = tmp_path / "subir.xlsx"; build_xlsx(xl)
    assert c1.post("/api/archivo", files={"file": ("SEPTIEMBRE.xlsx", xl.read_bytes())}).status_code == 200
    c1.put("/api/reglas/novedades", json={"cambios": [{"texto": "NOVEDAD RARA", "efecto": "ignora"}]})
    fid = c1.post("/api/formaciones", json={"nombre": "Turno B", "fecha": "2026-10-01", "filtros": {"turno": ["B"]}}).json()["formacion"]["id"]
    c1.post(f"/api/formaciones/{fid}/marcar", json={"funcionario_id": "1005", "presente": True})
    assert app1.state.ctx.syncer.sincronizar() >= 4
    assert gh.datos("OFTIC.xlsx")[:2] == b"PK" and b"SEPTIEMBRE.xlsx" in gh.datos("OFTIC.meta.json")
    # --- Render reinicia: disco nuevo y vacío
    d2 = tmp_path / "i2"; d2.mkdir()
    app2 = create_app(settings(d2, gh)); c2 = login(app2)
    est = c2.get("/api/archivo/estado").json()
    assert est["cargado"] is True and est["registros"] == 11 and est["nombre_original"] == "SEPTIEMBRE.xlsx"   # sin subir nada
    assert "OFTIC.xlsx" in est["respaldo"]["restaurados"]
    assert c2.get("/api/dashboard?fecha=2026-10-01").json()["kpis"]["fuerza_efectiva"] == 11
    assert c2.get("/api/reglas/novedades?fecha=2026-10-01").json()["novedades"]                                # reglas restauradas
    nov = next(n for n in c2.get("/api/reglas/novedades?fecha=2026-10-01").json()["novedades"] if n["texto"] == "NOVEDAD RARA")
    assert nov["efecto"] == "ignora" and nov["origen"] == "personalizada"
    f = c2.get(f"/api/formaciones/{fid}").json()                                                               # formación y marcas restauradas
    assert f["resumen"]["presentes_esperados"] == 1
    assert any(a["accion"] == "archivo_cargado" for a in c2.get("/api/auditoria").json()["items"])           # auditoría restaurada
    # --- la edición en la instancia 2 también viaja al repositorio de datos
    p = c2.get("/api/personal?fecha=2026-10-01&q=ALFA").json()["items"][0]
    c2.patch(f"/api/personal/{p['id']}?fecha=2026-10-01", json={"version": p["version"], "cambios": {"RH": "O+"}})
    app2.state.ctx.syncer.sincronizar()
    wb = openpyxl.load_workbook(__import__("io").BytesIO(gh.datos("OFTIC.xlsx")))
    assert "O+" in [c.value for c in wb["OFTIC 2026"]["M"]]
