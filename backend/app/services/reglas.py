"""Carga y validación de reglas institucionales (reglas.yaml)."""
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..core.errors import ValidationFailed


def norm(text) -> str:
    """Mayúsculas, sin tildes, espacios colapsados. Base de toda comparación de texto."""
    if text is None:
        return ""
    t = unicodedata.normalize("NFKD", str(text))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().upper()


EFECTOS = ("excluye", "no_excluye", "ignora")  # ignora = no cuenta como novedad


@dataclass
class Categoria:
    id: str
    nombre: str
    grados: list
    patrones: list = field(default_factory=list)


@dataclass
class Reglas:
    raw: dict
    hoja: str
    columnas: dict
    columnas_fecha: list
    columnas_no_editables: list
    categorias: list
    tipos: dict
    reglas_novedad: list
    efecto_defecto: str
    vencidas_no_excluyen: bool
    dias_proximas: int
    aptitud_excluyente: set
    partes: dict
    jerarquia: dict = field(default_factory=dict)
    fin_exclusivo: bool = True   # la fecha de presentación ya es día disponible
    overrides: dict = field(default_factory=dict)   # texto normalizado -> {texto, tipo, efecto} (editable desde la app)
    tipos_cfg: dict = field(default_factory=dict)   # tipo -> {efecto?, aparte?} (editable desde la app)
    tipos_base: dict = field(default_factory=dict)  # tipos definidos en reglas.yaml
    tipos_propios: dict = field(default_factory=dict)      # tipos creados desde la app: id -> {nombre, color, aparte?}
    tipos_eliminados: list = field(default_factory=list)   # ids de tipos base ocultados desde la app

    # --- tipos de novedad efectivos (yaml + creados - eliminados) ------------
    def con_editables(self, overrides: dict, tipos_cfg: dict, propios: dict, eliminados) -> "Reglas":
        import dataclasses
        r = dataclasses.replace(self, overrides=overrides, tipos_cfg=tipos_cfg, tipos_propios=propios, tipos_eliminados=list(eliminados))
        elim = set(r.tipos_eliminados)
        tipos = {k: dict(v) for k, v in r.tipos_base.items() if k not in elim}
        for k, v in r.tipos_propios.items():
            tipos[k] = {"id": k, "nombre": v["nombre"], "color": v.get("color", "#7a8794"), "aparte": bool(v.get("aparte", False)), "propio": True}
        r.tipos = tipos
        return r

    # --- jerarquía ----------------------------------------------------------
    def rango(self, grado) -> int:
        """0..n-1 según jerarquía; civiles después; grado desconocido al final."""
        g = norm(grado)
        if g in self.jerarquia:
            return self.jerarquia[g]
        return len(self.jerarquia) if self.categoria_de(g) == "civiles" else len(self.jerarquia) + 1

    # --- clasificación de grado -------------------------------------------
    def categoria_de(self, grado) -> str | None:
        g = norm(grado)
        for c in self.categorias:
            if g in c.grados or any(p.search(g) for p in c.patrones):
                return c.id
        return None

    # --- clasificación de novedad -----------------------------------------
    def clasificar_novedad(self, texto) -> tuple[str, str]:
        """Devuelve (tipo, efecto) para un texto de novedad no vacío."""
        e = self.explicar(texto)
        return e["tipo"], e["efecto"]

    def explicar(self, texto) -> dict:
        """Cómo se clasifica un texto de novedad y por qué (excepción propia > regla > por defecto)."""
        t = norm(texto)
        if t in self.overrides and self.overrides[t]["tipo"] in self.tipos:
            o = self.overrides[t]
            return {"tipo": o["tipo"], "efecto": o["efecto"], "origen": "personalizada", "patron": None}
        for patron, tipo, efecto in self.reglas_novedad:
            if patron.search(t) and tipo in self.tipos:
                fijo = self.tipos_cfg.get(tipo, {}).get("efecto")
                if fijo:   # el efecto configurado para TODO el tipo prevalece sobre la regla general
                    return {"tipo": tipo, "efecto": fijo, "origen": "tipo", "patron": patron.pattern}
                return {"tipo": tipo, "efecto": efecto, "origen": "regla", "patron": patron.pattern}
        fijo = self.tipos_cfg.get("SIN_CLASIFICAR", {}).get("efecto")
        if fijo:
            return {"tipo": "SIN_CLASIFICAR", "efecto": fijo, "origen": "tipo", "patron": None}
        return {"tipo": "SIN_CLASIFICAR", "efecto": self.efecto_defecto, "origen": "defecto", "patron": None}

    def es_aparte(self, tipo) -> bool:
        """¿Los funcionarios con este tipo de novedad se muestran en un parte aparte (p. ej. comisión)?"""
        cfg = self.tipos_cfg.get(tipo, {})
        return bool(cfg["aparte"]) if "aparte" in cfg else bool(self.tipos.get(tipo, {}).get("aparte"))


def load_reglas(path: Path) -> Reglas:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    cats, vistos = [], {}
    for c in raw["categorias"]:
        grados = [norm(g) for g in c.get("grados", [])]
        for g in grados:
            if g in vistos:  # un grado no puede contarse en dos categorías
                raise ValidationFailed(f"El grado {g} está en dos categorías: {vistos[g]} y {c['id']}")
            vistos[g] = c["id"]
        cats.append(Categoria(c["id"], c["nombre"], grados, [re.compile(p) for p in c.get("patrones", [])]))
    nov = raw["novedades"]
    tipos = {t["id"]: t for t in nov["tipos"]}
    reglas = []
    for r in nov["reglas"]:
        if r["tipo"] not in tipos:
            raise ValidationFailed(f"Regla de novedad con tipo desconocido: {r['tipo']}")
        if r["efecto"] not in EFECTOS:
            raise ValidationFailed(f"Efecto inválido: {r['efecto']}")
        reglas.append((re.compile(norm(r["patron"])), r["tipo"], r["efecto"]))
    x = raw["excel"]
    return Reglas(
        raw=raw, hoja=x["hoja"], columnas=x["columnas"], columnas_fecha=x.get("columnas_fecha", []),
        columnas_no_editables=x.get("columnas_no_editables", []), categorias=cats, tipos=tipos, tipos_base={k: dict(v) for k, v in tipos.items()},
        reglas_novedad=reglas, efecto_defecto=nov.get("efecto_por_defecto", "excluye"),
        vencidas_no_excluyen=nov.get("vencidas_no_excluyen", True),
        dias_proximas=nov.get("dias_proximas_a_vencer", 7),
        fin_exclusivo=nov.get("presentacion_es_dia_disponible", True),
        aptitud_excluyente={norm(a) for a in raw.get("aptitud_excluyente", [])},
        partes={p["id"]: p for p in raw["partes"]},
        jerarquia={norm(g): i for i, g in enumerate(raw.get("jerarquia", []))},
    )
