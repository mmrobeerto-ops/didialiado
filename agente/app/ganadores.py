"""Competencia del mes, premios ganados y control de entregas (premios 2027).

- Competencia: viajes de cada chofer en el mes (reporte oficial de DiDi), quién llegó primero a 750 (Premio Mayor)
  y cuánto le falta a cada quien.
- Premios ganados: al cerrar cada mes se anota solo el Premio Mayor (el primero en llegar a 750; su monto depende
  de los viajes del equipo) y, en cuanto alguien completa la Bienvenida, su lavado de regalo. Quedan "pendientes"
  hasta que el admin marca que ya se entregaron. Los puntos y la constancia se ven en la sección de puntos.
- Si el reporte no deja claro quién llegó primero, el admin puede elegir al ganador entre los que llegaron a 750.
"""
import time
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import db
from . import puntos as P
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


def _siguiente(v: int) -> dict:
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
    """Premios ganados según el reporte: Premio Mayor de cada mes cerrado y Bienvenidas completas."""
    cond, por, semanas, ult = _datos(con)
    if not ult:
        return []
    actual = mes_de_semana(ult)
    out = []
    for mes in sorted({m for p in por.values() for m in p}):
        if mes >= actual or mes < P.INICIO_PUNTOS:  # el Premio Mayor nuevo empieza con los puntos
            continue
        c = P.carrera_mayor(con, mes)
        t = c["primero"]
        if t and t in cond:
            out.append({"tel": t, "nombre": cond[t]["nombre"], "mes": mes, "dinamica": "Premio Mayor",
                        "premio": f"Premio Mayor: ${c['monto']:,} en {P.MAYOR_SERVICIOS}", "viajes": por[t].get(mes, 0),
                        "etapa": H.etapa(cond[t]["alta"], _d1(mes))})
    for tel, c in cond.items():
        b = _bienvenida(c["alta"], semanas.get(tel, []), ult)
        if b and b["mes"] >= P.INICIO_PUNTOS:  # los premios de 2026 ya se anotaron aparte
            out.append({"tel": tel, "nombre": c["nombre"], "mes": b["mes"], "dinamica": "Bienvenida",
                        "premio": "Bienvenida: " + P.REGALO.lower(), "viajes": b["viajes"], "etapa": "e1"})
    return out


class Confirmacion(BaseModel):
    confirmar: str = ""


@router.post("/admin/premios/reiniciar")
def reiniciar(datos: Confirmacion, x_admin_key: str | None = Header(default=None)):
    """Empieza de cero con los premios: borra los premios ganados (pendientes y entregados) y los canjes de puntos.
    No toca viajes ni conductores. Los premios nuevos se generan solos con la dinámica nueva."""
    _admin(x_admin_key)
    if datos.confirmar.strip().upper() != "BORRAR":
        raise HTTPException(400, "Escribe BORRAR para confirmar.")
    iniciar()
    P.iniciar()
    with db.conexion() as con:
        g = con.execute("DELETE FROM premios_ganados").rowcount
        k = con.execute("DELETE FROM canjes").rowcount
    return {"ok": True, "premios_borrados": g, "canjes_borrados": k}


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
    with db.conexion() as con:
        cm = P.carrera_mayor(con, mes)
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
                      "proximo_cambio": cambio, "siguiente": _siguiente(v), "llego_900": cm["llegaron"].get(tel),
                      "primero_900": cm["primero"] == tel,
                      "mayor_calificado": v >= META_CARRERA, "mayor_ganador": (tel, mes) in mayor})
    filas.sort(key=lambda f: -f["viajes"])
    for i, f in enumerate(filas):
        f["lugar"] = i + 1
    etapas = []
    for et in ("e1", "e2", "e3", None):
        g = [f for f in filas if f["etapa"] == et]
        if g:
            etapas.append({"etapa": et, "nombre": _nombre_etapa(et), "conductores": len(g), "viajes": sum(f["viajes"] for f in g),
                           "llegaron_900": sum(1 for f in g if f["mayor_calificado"])})
    return {"mes": mes, "nombre_mes": nombre_mes(mes), "en_curso": mes == actual, "corte": ult,
            "meses": [{"mes": m, "nombre": nombre_mes(m)} for m in meses], "filas": filas, "etapas": etapas,
            "total_viajes": sum(f["viajes"] for f in filas), "meta_mayor": META_CARRERA,
            "premio_mayor": cm["monto"], "escala_mayor": [{"desde": d, "monto": m} for d, m in reversed(P.MAYOR_ESCALA)]}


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
    """El admin elige al ganador del Premio Mayor entre los que llegaron a 750 (si el reporte no deja claro quién fue primero)."""
    _admin(x_admin_key)
    c = competencia(m.mes)
    f = next((f for f in c["filas"] if f["tel"] == m.tel), None)
    if not f or not f["mayor_calificado"]:
        raise HTTPException(400, f"Para el Premio Mayor necesita {META_CARRERA} viajes en el mes")
    with db.conexion() as con:
        con.execute("DELETE FROM premios_ganados WHERE mes=? AND dinamica='Premio Mayor' AND estado='pendiente'", (m.mes,))
        con.execute("""INSERT OR IGNORE INTO premios_ganados(tel, nombre, mes, dinamica, premio, viajes, etapa, creado)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (m.tel, f["nombre"], m.mes, "Premio Mayor", f"Premio Mayor: ${c['premio_mayor']:,} en {P.MAYOR_SERVICIOS}",
                     f["viajes"], f["etapa"], time.time()))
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
