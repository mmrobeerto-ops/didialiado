"""Competencia del mes, premios ganados y control de entregas, separados por etapa.

- Competencia: viajes de cada chofer en el mes (reporte oficial de DiDi), su etapa, el nivel que ya alcanzó,
  cuánto le falta para el siguiente y si va calificado al Premio Mayor (950).
- Premios ganados: se calculan solos al cerrar cada mes (Meta Plata/Oro por etapa y Lealtad) y en cuanto alguien
  completa la Bienvenida. Quedan "pendientes" hasta que el admin marca que ya se entregaron.
- El Premio Mayor también pide la mejor tasa de aceptación, que no viene en el reporte: el admin elige al ganador
  entre los calificados.
- La etapa de cada mes es la que tenía el chofer el día 1 (si cambia a media mes se marca, pero conserva sus metas).
"""
import time
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import db
from . import herramientas as H
from .cuentas import META_CARRERA, mes_de_semana, nombre_mes
from .equipo import _admin, nombre_corto

router = APIRouter()

ESQUEMA = """
CREATE TABLE IF NOT EXISTS premios_ganados (
  id INTEGER PRIMARY KEY AUTOINCREMENT, tel TEXT NOT NULL, nombre TEXT, mes TEXT NOT NULL, dinamica TEXT NOT NULL,
  premio TEXT, viajes INTEGER, etapa TEXT, estado TEXT NOT NULL DEFAULT 'pendiente', entregado_en REAL, nota TEXT,
  creado REAL, UNIQUE(tel, mes, dinamica));
"""


def iniciar():
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def _d1(mes: str) -> date:
    a, m = map(int, mes.split("-"))
    return date(a, m, 1)


def _fin(mes: str) -> date:
    d = _d1(mes)
    return (d.replace(year=d.year + 1, month=1) if d.month == 12 else d.replace(month=d.month + 1)) - timedelta(days=1)


def _mes_ant(mes: str) -> str:
    d = _d1(mes) - timedelta(days=1)
    return f"{d.year}-{d.month:02d}"


def _nombre_etapa(et: str | None) -> str:
    return H.ETAPAS[et]["nombre"] if et in H.ETAPAS else "Sin fecha de alta"


def _nivel(et: str | None, v: int):
    """Nivel más alto alcanzado en el mes (los niveles no se suman)."""
    mejor = None
    for viajes, nivel, premio, _ in H.METAS.get(et or "", []):
        if v >= viajes:
            mejor = {"nivel": nivel, "premio": H.PREMIOS[premio], "meta": viajes}
    return mejor


def _siguiente(et: str | None, v: int) -> dict:
    for viajes, nivel, _, _ in H.METAS.get(et or "", []):
        if v < viajes:
            return {"nombre": nivel, "meta": viajes, "faltan": viajes - v}
    if et == "e3" and v < H.LEALTAD_MES:
        return {"nombre": "Lealtad (mes)", "meta": H.LEALTAD_MES, "faltan": H.LEALTAD_MES - v}
    return {"nombre": "Premio Mayor", "meta": META_CARRERA, "faltan": max(0, META_CARRERA - v)}


def _datos(con):
    cond = {f["tel"]: dict(f) for f in con.execute("SELECT tel, nombre, alta FROM conductores")}
    por: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    semanas: dict[str, list] = defaultdict(list)
    ult = None
    for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana"):
        por[f["tel"]][mes_de_semana(f["corte"])] += f["viajes"] or 0
        semanas[f["tel"]].append((f["corte"], f["viajes"] or 0))
        ult = max(ult or f["corte"], f["corte"])
    return cond, por, semanas, ult


def _bienvenida(alta: str | None, semanas: list, ult: str):
    d = H._fecha_alta(alta)
    if not d:
        return None
    fin = d + timedelta(days=H.BIENVENIDA_DIAS)
    v = sum(n for c, n in semanas
            if date.fromisoformat(c[:10]) >= d and date.fromisoformat(c[:10]) - timedelta(days=6) < fin)
    if v < H.BIENVENIDA_VIAJES:
        return None
    cuando = min(fin, date.fromisoformat(ult[:10]))
    return {"viajes": v, "mes": f"{cuando.year}-{cuando.month:02d}"}


def calcular(con) -> list[dict]:
    """Premios ganados según el reporte: meses cerrados (niveles y Lealtad) y Bienvenidas completas."""
    cond, por, semanas, ult = _datos(con)
    if not ult:
        return []
    actual = mes_de_semana(ult)
    out = []
    for tel, c in cond.items():
        meses = por.get(tel, {})
        for mes, v in sorted(meses.items()):
            if mes >= actual:
                continue
            et = H.etapa(c["alta"], _d1(mes))
            n = _nivel(et, v)
            if n:
                out.append({"tel": tel, "nombre": c["nombre"], "mes": mes, "dinamica": n["nivel"], "premio": n["premio"],
                            "viajes": v, "etapa": et})
            if et == "e3" and v >= H.LEALTAD_MES:
                racha, m = 0, mes
                while meses.get(m, 0) >= H.LEALTAD_MES:
                    racha, m = racha + 1, _mes_ant(m)
                if racha % H.LEALTAD_MESES == 0:
                    out.append({"tel": tel, "nombre": c["nombre"], "mes": mes, "dinamica": "Lealtad",
                                "premio": H.PREMIOS["cupon"], "viajes": v, "etapa": et})
        b = _bienvenida(c["alta"], semanas.get(tel, []), ult)
        if b:
            out.append({"tel": tel, "nombre": c["nombre"], "mes": b["mes"], "dinamica": "Bienvenida",
                        "premio": H.PREMIOS["basico"], "viajes": b["viajes"], "etapa": "e1"})
    return out


def sincronizar() -> int:
    """Guarda los premios nuevos como pendientes. Los que ya estaban (y su estado de entrega) no se tocan."""
    iniciar()
    n = 0
    with db.conexion() as con:
        for g in calcular(con):
            cur = con.execute(
                """INSERT OR IGNORE INTO premios_ganados(tel, nombre, mes, dinamica, premio, viajes, etapa, creado)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (g["tel"], g["nombre"], g["mes"], g["dinamica"], g["premio"], g["viajes"], g["etapa"], time.time()))
            n += cur.rowcount
    return n


def competencia(mes: str | None = None) -> dict:
    iniciar()
    with db.conexion() as con:
        cond, por, _, ult = _datos(con)
        mayor = {(f["tel"], f["mes"]) for f in con.execute("SELECT tel, mes FROM premios_ganados WHERE dinamica='Premio Mayor'")}
    if not ult:
        return {"mes": None, "meses": [], "filas": [], "etapas": []}
    actual = mes_de_semana(ult)
    meses = sorted({m for p in por.values() for m in p}, reverse=True)
    mes = mes if mes in meses else actual
    filas = []
    for tel, c in cond.items():
        v = por.get(tel, {}).get(mes, 0)
        if v <= 0:
            continue
        et = H.etapa(c["alta"], _d1(mes))
        et_fin = H.etapa(c["alta"], min(_fin(mes), date.fromisoformat(ult[:10])))
        cambio = H.cambio_de_etapa(c["alta"], min(_fin(mes), date.fromisoformat(ult[:10]))) if mes == actual else None
        filas.append({"tel": tel, "nombre": c["nombre"], "viajes": v, "etapa": et, "etapa_nombre": _nombre_etapa(et),
                      "subio": et_fin != et and et is not None, "subio_a": _nombre_etapa(et_fin) if et_fin != et else None,
                      "proximo_cambio": cambio, "nivel": _nivel(et, v), "siguiente": _siguiente(et, v),
                      "mayor_calificado": v >= META_CARRERA, "mayor_ganador": (tel, mes) in mayor})
    filas.sort(key=lambda f: -f["viajes"])
    for i, f in enumerate(filas):
        f["lugar"] = i + 1
    etapas = []
    for et in ("e1", "e2", "e3", None):
        g = [f for f in filas if f["etapa"] == et]
        if g:
            etapas.append({"etapa": et, "nombre": _nombre_etapa(et), "conductores": len(g), "viajes": sum(f["viajes"] for f in g),
                           "con_nivel": sum(1 for f in g if f["nivel"])})
    return {"mes": mes, "nombre_mes": nombre_mes(mes), "en_curso": mes == actual, "corte": ult,
            "meses": [{"mes": m, "nombre": nombre_mes(m)} for m in meses], "filas": filas, "etapas": etapas,
            "total_viajes": sum(f["viajes"] for f in filas), "meta_mayor": META_CARRERA}


def ganadores() -> dict:
    nuevos = sincronizar()
    with db.conexion() as con:
        filas = [dict(f) for f in con.execute("SELECT * FROM premios_ganados ORDER BY mes DESC, estado DESC, nombre")]
    for f in filas:
        f["etapa_nombre"] = _nombre_etapa(f["etapa"])
        f["nombre_mes"] = nombre_mes(f["mes"])
    pend = [f for f in filas if f["estado"] == "pendiente"]
    return {"filas": filas, "nuevos": nuevos, "pendientes": len(pend), "entregados": len(filas) - len(pend)}


# ---------- rutas ----------
@router.get("/admin/competencia")
def ver_competencia(mes: str | None = None, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return competencia(mes)


@router.get("/admin/ganadores")
def ver_ganadores(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return ganadores()


class Entrega(BaseModel):
    nota: str = Field(default="", max_length=300)


@router.post("/admin/ganadores/{gid}/entregar")
def entregar(gid: int, e: Entrega, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    with db.conexion() as con:
        cur = con.execute("UPDATE premios_ganados SET estado='entregado', entregado_en=?, nota=? WHERE id=?",
                          (time.time(), e.nota.strip() or None, gid))
    if not cur.rowcount:
        raise HTTPException(404, "Ese premio no existe")
    return {"ok": True}


@router.post("/admin/ganadores/{gid}/pendiente")
def deshacer(gid: int, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    with db.conexion() as con:
        con.execute("UPDATE premios_ganados SET estado='pendiente', entregado_en=NULL WHERE id=?", (gid,))
    return {"ok": True}


class Mayor(BaseModel):
    tel: str = Field(min_length=10, max_length=16)
    mes: str = Field(pattern=r"^\d{4}-\d{2}$")


@router.post("/admin/ganadores/mayor")
def marcar_mayor(m: Mayor, x_admin_key: str | None = Header(default=None)):
    """El admin elige al ganador del Premio Mayor entre los calificados (950+), tras revisar la tasa de aceptación."""
    _admin(x_admin_key)
    c = competencia(m.mes)
    f = next((f for f in c["filas"] if f["tel"] == m.tel), None)
    if not f or not f["mayor_calificado"]:
        raise HTTPException(400, f"Para el Premio Mayor necesita {META_CARRERA} viajes en el mes")
    with db.conexion() as con:
        con.execute("DELETE FROM premios_ganados WHERE mes=? AND dinamica='Premio Mayor' AND estado='pendiente'", (m.mes,))
        con.execute("""INSERT OR IGNORE INTO premios_ganados(tel, nombre, mes, dinamica, premio, viajes, etapa, creado)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (m.tel, f["nombre"], m.mes, "Premio Mayor", H.PREMIOS["mayor"], f["viajes"], f["etapa"], time.time()))
    return {"ok": True}


@router.get("/api/ganadores")
def publicos():
    """Premios ya entregados, para la página: nombre + inicial, sin teléfonos, y respeta a quien se ocultó."""
    iniciar()
    with db.conexion() as con:
        filas = con.execute(
            """SELECT nombre, mes, dinamica, premio FROM premios_ganados
               WHERE estado='entregado' AND tel NOT IN (SELECT tel FROM podio_ocultos)
               ORDER BY mes DESC, entregado_en DESC LIMIT 24""").fetchall()
    return {"ganadores": [{"nombre": nombre_corto(f["nombre"]), "mes": nombre_mes(f["mes"]), "dinamica": f["dinamica"],
                           "premio": (f["premio"] or "").split(":")[0]} for f in filas]}
