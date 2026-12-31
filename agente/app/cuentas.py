"""Perfil del conductor ("Mi cuenta"): los choferes del reporte de DiDi entran con su celular y un PIN.

- El PIN (6 dígitos) lo genera el administrador en el panel y se lo manda por WhatsApp. Se guarda cifrado.
- Tras 5 intentos fallidos el celular se bloquea 15 minutos.
- El perfil muestra sus viajes por semana (reportes de DiDi), el mes, su siguiente meta y el avance del grupo
  (ranking de la última semana con nombre + inicial, sin teléfonos).
"""
import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from . import db
from .equipo import _admin, nombre_corto

router = APIRouter()
SESION_DIAS = 60
MAX_FALLOS = 5
BLOQUEO_SEG = 15 * 60
_FALLOS: dict[str, list[float]] = defaultdict(list)  # tel o ip → tiempos de intentos fallidos
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]

ESQUEMA = """
CREATE TABLE IF NOT EXISTS cuentas (
  tel TEXT PRIMARY KEY, pin_hash TEXT NOT NULL, sal TEXT NOT NULL, creado REAL, ultimo_acceso REAL);
-- Choferes que no quieren aparecer en el podio público (lo deciden en Mi cuenta o lo marca el admin)
CREATE TABLE IF NOT EXISTS podio_ocultos (tel TEXT PRIMARY KEY, desde REAL);
CREATE TABLE IF NOT EXISTS sesiones (
  token_hash TEXT PRIMARY KEY, tel TEXT NOT NULL, expira REAL NOT NULL);
"""


def iniciar():
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def _hash_pin(pin: str, sal: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(sal), 120_000).hex()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _tel(x: str) -> str:
    return "".join(c for c in str(x) if c.isdigit())[-10:]


def nuevo_pin(tel: str) -> str:
    pin = f"{secrets.randbelow(10**6):06d}"
    sal = secrets.token_hex(16)
    with db.conexion() as con:
        con.execute("""INSERT INTO cuentas(tel, pin_hash, sal, creado) VALUES (?,?,?,?)
                       ON CONFLICT(tel) DO UPDATE SET pin_hash=excluded.pin_hash, sal=excluded.sal""",
                    (tel, _hash_pin(pin, sal), sal, time.time()))
        con.execute("DELETE FROM sesiones WHERE tel=?", (tel,))  # el PIN nuevo cierra las sesiones abiertas
    _FALLOS.pop(tel, None)
    return pin


def _bloqueado(clave: str) -> bool:
    ahora = time.time()
    _FALLOS[clave] = [t for t in _FALLOS[clave] if ahora - t < BLOQUEO_SEG]
    return len(_FALLOS[clave]) >= MAX_FALLOS


def _tel_de_sesion(authorization: str | None) -> str:
    token = (authorization or "").removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(401, "Inicia sesión")
    with db.conexion() as con:
        f = con.execute("SELECT tel FROM sesiones WHERE token_hash=? AND expira>?", (_hash_token(token), time.time())).fetchone()
    if not f:
        raise HTTPException(401, "Tu sesión terminó. Vuelve a entrar.")
    return f["tel"]


# ---------- semanas y meses ----------
def lunes_de(corte: str) -> date:
    """'Data hasta' D cubre hasta el día anterior; la semana de DiDi va de lunes a domingo."""
    d = date.fromisoformat(corte[:10]) - timedelta(days=1)
    return d - timedelta(days=d.weekday())


def mes_de_semana(corte: str) -> str:
    """La semana cuenta para el mes de su jueves (día central), aunque el reporte sea diario o parcial."""
    d = lunes_de(corte) + timedelta(days=3)
    return f"{d.year}-{d.month:02d}"


def nombre_mes(clave: str) -> str:
    a, m = clave.split("-")
    return f"{MESES[int(m) - 1]} {a}"


# ---------- público ----------
class Entrada(BaseModel):
    tel: str = Field(min_length=10, max_length=16)
    pin: str = Field(min_length=4, max_length=8)


@router.post("/api/cuenta/entrar")
def entrar(datos: Entrada, request: Request):
    tel = _tel(datos.tel)
    ip = "ip:" + (request.client.host if request.client else "?")
    if _bloqueado(tel) or _bloqueado(ip):
        raise HTTPException(429, "Demasiados intentos. Espera 15 minutos o pide un PIN nuevo a tu asesor.")
    with db.conexion() as con:
        c = con.execute("SELECT pin_hash, sal FROM cuentas WHERE tel=?", (tel,)).fetchone()
    if not c or not hmac.compare_digest(c["pin_hash"], _hash_pin(datos.pin.strip(), c["sal"])):
        _FALLOS[tel].append(time.time())
        _FALLOS[ip].append(time.time())
        raise HTTPException(401, "Celular o PIN incorrecto")
    _FALLOS.pop(tel, None)
    token = secrets.token_urlsafe(32)
    with db.conexion() as con:
        con.execute("DELETE FROM sesiones WHERE expira<?", (time.time(),))
        con.execute("INSERT INTO sesiones(token_hash, tel, expira) VALUES (?,?,?)",
                    (_hash_token(token), tel, time.time() + SESION_DIAS * 86400))
        con.execute("UPDATE cuentas SET ultimo_acceso=? WHERE tel=?", (time.time(), tel))
    return {"token": token}


@router.post("/api/cuenta/salir")
def salir(authorization: str | None = Header(default=None)):
    token = (authorization or "").removeprefix("Bearer ").strip()
    with db.conexion() as con:
        con.execute("DELETE FROM sesiones WHERE token_hash=?", (_hash_token(token),))
    return {"ok": True}


@router.get("/api/cuenta")
def perfil(authorization: str | None = Header(default=None)):
    tel = _tel_de_sesion(authorization)
    with db.conexion() as con:
        c = con.execute("SELECT * FROM conductores WHERE tel=?", (tel,)).fetchone()
        if not c:
            raise HTTPException(404, "Ya no apareces en el reporte del equipo. Escríbenos por WhatsApp.")
        mias = [dict(r) for r in con.execute("SELECT corte, viajes, horas FROM viajes_semana WHERE tel=? ORDER BY corte", (tel,))]
        ult = con.execute("SELECT MAX(corte) AS c FROM viajes_semana").fetchone()["c"]
        grupo = [dict(r) for r in con.execute(
            """SELECT v.tel, v.viajes, v.horas, c.nombre FROM viajes_semana v JOIN conductores c ON c.tel=v.tel
               WHERE v.corte=? ORDER BY v.viajes DESC, v.horas DESC""", (ult,))] if ult else []
        foto = con.execute("SELECT foto FROM equipo WHERE tel=? AND estado='aprobado'", (tel,)).fetchone()
        oculto = con.execute("SELECT 1 FROM podio_ocultos WHERE tel=?", (tel,)).fetchone() is not None
        from . import puntos
        pts = puntos.estado(con, tel)
        carrera_m = puntos.carrera_mayor(con, mes_de_semana(ult)) if ult else None

    meses: dict[str, int] = defaultdict(int)
    for s in mias:
        meses[mes_de_semana(s["corte"])] += s["viajes"] or 0
    esta = next((s for s in mias if s["corte"] == ult), None)
    activos = [g for g in grupo if (g["viajes"] or 0) > 0]
    lugar = next((i + 1 for i, g in enumerate(activos) if g["tel"] == tel), None)
    ranking = [{"nombre": nombre_corto(g["nombre"]), "viajes": g["viajes"], "yo": g["tel"] == tel} for g in activos]

    return {
        "nombre": " ".join(p.capitalize() for p in (c["nombre"] or "").split()),
        "corto": nombre_corto(c["nombre"]),
        "origen": c["origen"], "estatus": c["estatus"], "alta": c["alta"], "ultimo_viaje": c["ultimo_viaje"],
        "foto": "/api/equipo/foto/" + foto["foto"] if foto else None,
        "corte": ult,
        "semana": {"viajes": esta["viajes"] if esta else 0, "horas": esta["horas"] if esta else 0},
        "semanas": mias[-8:],
        "meses": [{"mes": k, "nombre": nombre_mes(k), "viajes": v} for k, v in sorted(meses.items())],
        "total": sum(s["viajes"] or 0 for s in mias),
        "podio_visible": not oculto,
        "puntos": {k: pts[k] for k in ("saldo", "alcanza_para", "siguiente", "vencidos", "empieza", "puntos_constancia",
                                       "constancia_mes", "canjes")},
        "catalogo": [{"puntos": n, "premio": p} for n, p, _ in puntos.CATALOGO],
        "premio_mayor": {"meta": puntos.MAYOR_VIAJES, "premio": carrera_m["monto"] if carrera_m else 1000,
                         "ya_llego": bool(carrera_m and tel in carrera_m["llegaron"]),
                         "primero": bool(carrera_m and carrera_m["primero"] == tel)},
        "grupo": {"corte": ult, "viajes": sum(g["viajes"] or 0 for g in grupo), "conductores": len(grupo),
                  "activos": len(activos), "lugar": lugar, "ranking": ranking},
    }


def _podio_visible(tel: str, visible: bool):
    with db.conexion() as con:
        if visible:
            con.execute("DELETE FROM podio_ocultos WHERE tel=?", (tel,))
        else:
            con.execute("INSERT OR IGNORE INTO podio_ocultos(tel, desde) VALUES (?,?)", (tel, time.time()))


class Visible(BaseModel):
    visible: bool


@router.post("/api/cuenta/podio")
def mi_podio(datos: Visible, authorization: str | None = Header(default=None)):
    """El chofer decide si aparece (nombre + inicial) en el podio público de la página."""
    _podio_visible(_tel_de_sesion(authorization), datos.visible)
    return {"ok": True, "podio_visible": datos.visible}


@router.get("/api/podio")
def podio():
    """Los 3 primeros de la última semana del reporte, con nombre + inicial. Sin teléfonos."""
    with db.conexion() as con:
        ult = con.execute("SELECT MAX(corte) AS c FROM viajes_semana").fetchone()["c"]
        if not ult:
            return {"corte": None, "top": []}
        filas = con.execute(
            """SELECT c.nombre, v.viajes, e.foto FROM viajes_semana v JOIN conductores c ON c.tel=v.tel
               LEFT JOIN equipo e ON e.tel=v.tel AND e.estado='aprobado'
               WHERE v.corte=? AND v.viajes>0 AND v.tel NOT IN (SELECT tel FROM podio_ocultos)
               ORDER BY v.viajes DESC, v.horas ASC LIMIT 3""", (ult,)).fetchall()
    return {"corte": ult, "top": [{"nombre": nombre_corto(f["nombre"]), "viajes": f["viajes"],
                                   "foto": "/api/equipo/foto/" + f["foto"] if f["foto"] else None} for f in filas]}


META_CARRERA = 750  # igual que puntos.MAYOR_VIAJES


@router.get("/api/carrera")
def carrera():
    """Carrera del mes al Premio Mayor: el primero en llegar a 750 viajes en el mes.
    Toma el mes del último reporte. Solo nombre + inicial, sin teléfonos, y respeta a quien se ocultó."""
    with db.conexion() as con:
        ult = con.execute("SELECT MAX(corte) AS c FROM viajes_semana").fetchone()["c"]
        if not ult:
            return {"mes": None, "meta": META_CARRERA, "top": [], "en_carrera": 0, "calificados": 0}
        mes = mes_de_semana(ult)
        ocultos = {f["tel"] for f in con.execute("SELECT tel FROM podio_ocultos")}
        nombres = {f["tel"]: f["nombre"] for f in con.execute("SELECT tel, nombre FROM conductores")}
        tot: dict[str, int] = defaultdict(int)
        for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana"):
            if mes_de_semana(f["corte"]) == mes:
                tot[f["tel"]] += f["viajes"] or 0
        from . import puntos
        c_mayor = puntos.carrera_mayor(con, mes)
    filas = sorted(((t, v) for t, v in tot.items() if v > 0 and t in nombres), key=lambda x: -x[1])
    top = [{"nombre": nombre_corto(nombres[t]), "viajes": v, "pct": min(100, round(v * 100 / META_CARRERA)),
            "faltan": max(0, META_CARRERA - v), "calificado": v >= META_CARRERA, "primero": t == c_mayor["primero"]}
           for t, v in filas if t not in ocultos][:5]
    return {"mes": mes, "nombre_mes": nombre_mes(mes), "corte": ult, "meta": META_CARRERA, "top": top,
            "premio": c_mayor["monto"], "viajes_equipo": c_mayor["viajes_equipo"],
            "en_carrera": len(filas), "calificados": sum(1 for _, v in filas if v >= META_CARRERA)}


# ---------- administración ----------
@router.get("/admin/cuentas")
def lista(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    with db.conexion() as con:
        ult = con.execute("SELECT MAX(corte) AS c FROM viajes_semana").fetchone()["c"]
        filas = con.execute(
            """SELECT c.tel, c.nombre, c.origen, c.estatus, v.viajes, a.creado AS pin_creado, a.ultimo_acceso,
               (o.tel IS NOT NULL) AS podio_oculto
               FROM conductores c LEFT JOIN viajes_semana v ON v.tel=c.tel AND v.corte=?
               LEFT JOIN podio_ocultos o ON o.tel=c.tel
               LEFT JOIN cuentas a ON a.tel=c.tel ORDER BY COALESCE(v.viajes,0) DESC, c.nombre""", (ult,)).fetchall()
    return {"corte": ult, "conductores": [dict(f) for f in filas]}


@router.post("/admin/cuentas/{tel}/pin")
def generar_pin(tel: str, x_admin_key: str | None = Header(default=None)):
    """Crea o cambia el PIN de un chofer. Se muestra una sola vez: mándaselo por WhatsApp."""
    _admin(x_admin_key)
    tel = _tel(tel)
    with db.conexion() as con:
        c = con.execute("SELECT nombre FROM conductores WHERE tel=?", (tel,)).fetchone()
    if not c:
        raise HTTPException(404, "Ese celular no está en el reporte")
    return {"tel": tel, "nombre": c["nombre"], "pin": nuevo_pin(tel)}


@router.post("/admin/cuentas/faltantes")
def generar_faltantes(x_admin_key: str | None = Header(default=None)):
    """Crea PIN a todos los choferes del reporte que todavía no tienen."""
    _admin(x_admin_key)
    with db.conexion() as con:
        filas = con.execute("""SELECT c.tel, c.nombre FROM conductores c LEFT JOIN cuentas a ON a.tel=c.tel
                               WHERE a.tel IS NULL ORDER BY c.nombre""").fetchall()
    return [{"tel": f["tel"], "nombre": f["nombre"], "pin": nuevo_pin(f["tel"])} for f in filas]


@router.post("/admin/cuentas/{tel}/podio/{accion}")
def admin_podio(tel: str, accion: str, x_admin_key: str | None = Header(default=None)):
    """accion: mostrar | ocultar"""
    _admin(x_admin_key)
    if accion not in {"mostrar", "ocultar"}:
        raise HTTPException(400, "Acción inválida")
    _podio_visible(_tel(tel), accion == "mostrar")
    return {"ok": True}
