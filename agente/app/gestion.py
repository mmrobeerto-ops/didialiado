"""Embudo como lo mide DiDi, reporte mensual para DiDi, agenda de citas y costo por campaña.

- Embudo del mes: prospectos que llegaron por WhatsApp → cuántos ya tienen cuenta en DiDi → cuántos hicieron su
  primer viaje → cuántos llegaron a 120 viajes; más la foto de hoy del registro (reporte diario de DiDi) y los días
  promedio del alta al primer viaje.
- Reporte para DiDi: solo totales del mes, sin nombres ni teléfonos, listo para copiar o imprimir.
- Agenda: citas de la rutina diaria (llamar, visitar, registrar) con su nota; se marcan como hechas.
- Campañas: lo que se gastó en cada anuncio en el mes y la palabra que trae su mensaje de WhatsApp; con eso se
  atribuyen los prospectos y se calcula el costo por prospecto y por conductor que ya hizo su primer viaje.
"""
import calendar
import re
import time
import unicodedata
from collections import defaultdict
from datetime import date, datetime

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import db
from . import herramientas as H
from .cuentas import mes_de_semana, nombre_mes
from .equipo import _admin

router = APIRouter()

ESQUEMA = """
CREATE TABLE IF NOT EXISTS citas (id INTEGER PRIMARY KEY AUTOINCREMENT, tel TEXT, nombre TEXT NOT NULL,
  cuando TEXT NOT NULL, tipo TEXT NOT NULL, nota TEXT, hecho REAL, creado REAL);
CREATE TABLE IF NOT EXISTS campanas (id INTEGER PRIMARY KEY AUTOINCREMENT, mes TEXT NOT NULL, nombre TEXT NOT NULL,
  palabra TEXT, gasto REAL NOT NULL DEFAULT 0, creado REAL);
"""
PRIMER_VIAJE_MAX = 90  # días
TIPOS_CITA = {"llamar": "Llamar", "visita": "Visita", "registro": "Registro en la app", "seguimiento": "Seguimiento"}


def iniciar():
    from . import ganadores, seguimiento, validacion  # tablas que leemos: cada módulo crea las suyas
    seguimiento.iniciar(); validacion.iniciar(); ganadores.iniciar()
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def _mes(mes: str | None) -> str:
    if mes and re.fullmatch(r"\d{4}-\d{2}", mes):
        return mes
    return date.today().strftime("%Y-%m")


def _rango(mes: str) -> tuple[float, float]:
    a, m = map(int, mes.split("-"))
    ini = datetime(a, m, 1).timestamp()
    fin = datetime(a + (m == 12), m % 12 + 1, 1).timestamp()
    return ini, fin


def _sin_acentos(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")


def _pct(a: int, b: int) -> float | None:
    return round(a / b, 3) if b else None


def _viajes(con) -> tuple[dict, dict, dict]:
    """Viajes por mes de cada chofer, total histórico y primera semana con viajes."""
    por_mes, total, primero = defaultdict(lambda: defaultdict(int)), defaultdict(int), {}
    for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana ORDER BY corte"):
        v = f["viajes"] or 0
        por_mes[f["tel"]][mes_de_semana(f["corte"])] += v
        total[f["tel"]] += v
        if v > 0 and f["tel"] not in primero:
            primero[f["tel"]] = f["corte"][:10]
    return por_mes, total, primero


def _prospectos(con, ini: float, fin: float, primero: dict) -> tuple[list, dict, int, int]:
    """Los que escribieron a Gaxi en el mes. No cuentan los que solo aparecen en el reporte de DiDi
    (nunca nos escribieron) ni los conductores que ya manejaban y escribieron por soporte."""
    pros, contacto, del_reporte, soporte = [], {}, 0, 0
    for f in con.execute("SELECT tel, creado, origen, estatus_didi FROM interesados WHERE creado>=? AND creado<?", (ini, fin)):
        t = f["tel"]
        if (f["origen"] or "") == "Reporte DiDi":
            del_reporte += 1
            continue
        dia = date.fromtimestamp(f["creado"])
        if t in primero and date.fromisoformat(primero[t]) < dia:
            soporte += 1
            continue
        pros.append(t)
        contacto[t] = (dia, f["estatus_didi"])
    return pros, contacto, del_reporte, soporte


def embudo(con, mes: str) -> dict:
    ini, fin = _rango(mes)
    cond = {f["tel"]: dict(f) for f in con.execute("SELECT tel, alta, estatus FROM conductores")}
    por_mes, total, primero = _viajes(con)
    pros, contacto, del_reporte, soporte = _prospectos(con, ini, fin, primero)
    # Cuenta en DiDi: ya es conductor o DiDi ya lo tiene en registro (en proceso o listo para conducir)
    con_cuenta = [t for t in pros if t in cond or contacto[t][1]]
    con_viaje = [t for t in con_cuenta if t in primero]
    con_120 = [t for t in con_viaje if total.get(t, 0) >= H.BIENVENIDA_VIAJES]

    altas = [t for t, c in cond.items() if (c["alta"] or "")[:7] == mes]
    altas_viaje = [t for t in altas if t in primero]
    # Primer viaje de verdad: el primero que vemos en el reporte, a menos de 90 días de su alta (los veteranos
    # aparecen "por primera vez" cuando empezamos a subir reportes y no cuentan)
    dias = []
    for t, c in cond.items():
        a = H._fecha_alta(c["alta"])
        if a and t in primero and primero[t][:7] == mes and (date.fromisoformat(primero[t]) - a).days <= PRIMER_VIAJE_MAX:
            dias.append(max(0, (date.fromisoformat(primero[t]) - a).days))
    activos = [t for t, m in por_mes.items() if m.get(mes, 0) > 0]
    viajes_mes = sum(m.get(mes, 0) for m in por_mes.values())

    hoy = {g: 0 for g in ("registro", "rechazado", "listo")}
    gente = {g: [] for g in hoy}  # quiénes son, para verlos desde el panel
    for f in con.execute("SELECT tel, nombre, grupo, detalle, ultimo_viaje FROM dia_lista ORDER BY nombre"):
        if f["grupo"] in hoy:
            hoy[f["grupo"]] += 1
            gente[f["grupo"]].append({"tel": f["tel"], "nombre": f["nombre"] or "", "detalle": f["detalle"] or ""})
    etapas = [
        {"clave": "prospectos", "nombre": "Prospectos por WhatsApp", "n": len(pros)},
        {"clave": "cuenta", "nombre": "Ya tienen cuenta en DiDi", "n": len(con_cuenta)},
        {"clave": "viaje", "nombre": "Hicieron su primer viaje", "n": len(con_viaje)},
        {"clave": "120", "nombre": f"Llegaron a {H.BIENVENIDA_VIAJES} viajes", "n": len(con_120)},
    ]
    for i, e in enumerate(etapas):
        e["pasa"] = _pct(e["n"], etapas[i - 1]["n"]) if i else None
    return {"mes": mes, "nombre_mes": nombre_mes(mes), "etapas": etapas, "hoy": hoy, "hoy_gente": gente,
            "fuera": {"del_reporte": del_reporte, "soporte": soporte},
            "altas": len(altas), "altas_con_viaje": len(altas_viaje),
            "primeros_viajes": len(dias),
            "dias_a_primer_viaje": round(sum(dias) / len(dias), 1) if dias else None,
            "activos": len(activos), "viajes_mes": viajes_mes,
            "viajes_por_activo": round(viajes_mes / len(activos), 1) if activos else None}


def _primer_mensaje(con, tels: list[str]) -> dict:
    if not tels:
        return {}
    marcas = ",".join("?" * len(tels))
    filas = con.execute(f"""SELECT tel, contenido FROM mensajes WHERE rol='user' AND tel IN ({marcas})
                            AND id IN (SELECT MIN(id) FROM mensajes WHERE rol='user' GROUP BY tel)""", tels)
    return {f["tel"]: _sin_acentos(f["contenido"]) for f in filas}


def campanas(con, mes: str) -> dict:
    ini, fin = _rango(mes)
    camps = [dict(f) for f in con.execute("SELECT id, nombre, palabra, gasto FROM campanas WHERE mes=? ORDER BY id", (mes,))]
    _, total, primero = _viajes(con)
    pros = _prospectos(con, ini, fin, primero)[0]
    primeros = _primer_mensaje(con, pros)
    cond = {f["tel"] for f in con.execute("SELECT tel FROM conductores")}
    asignado = set()
    for c in camps:
        p = _sin_acentos(c["palabra"] or "").strip()
        mios = [t for t in pros if p and t not in asignado and p in primeros.get(t, "")]
        asignado.update(mios)
        viaje = [t for t in mios if total.get(t, 0) > 0]
        c.update(prospectos=len(mios), cuenta=len([t for t in mios if t in cond]), primer_viaje=len(viaje),
                 por_prospecto=round(c["gasto"] / len(mios)) if mios else None,
                 por_conductor=round(c["gasto"] / len(viaje)) if viaje else None)
    gasto = sum(c["gasto"] for c in camps)
    viaje_todos = len([t for t in pros if total.get(t, 0) > 0])
    return {"mes": mes, "campanas": camps, "gasto": gasto, "sin_campana": len([t for t in pros if t not in asignado]),
            "prospectos": len(pros),
            "por_conductor_total": round(gasto / viaje_todos) if gasto and viaje_todos else None}


def reporte_didi(con, mes: str) -> dict:
    e = embudo(con, mes)
    ini, fin = _rango(mes)
    esc = con.execute("SELECT COUNT(*) AS n FROM escalamientos WHERE creado>=? AND creado<?", (ini, fin)).fetchone()["n"]
    val = con.execute("SELECT COUNT(*) AS n FROM validaciones WHERE creado>=? AND creado<?", (ini, fin)).fetchone()["n"]
    prem = con.execute("SELECT COUNT(*) AS n, SUM(estado='entregado') AS ent FROM premios_ganados WHERE mes=?", (mes,)).fetchone()
    filas = [
        ("Prospectos atendidos por WhatsApp", e["etapas"][0]["n"]),
        ("Prospectos validados en el Chatbot V3", val),
        ("Altas nuevas en DiDi (reporte oficial)", e["altas"]),
        ("Primeros viajes", e["primeros_viajes"]),
        ("Días promedio del alta al primer viaje", e["dias_a_primer_viaje"] if e["dias_a_primer_viaje"] is not None else "—"),
        ("Conductores activos (con al menos un viaje)", e["activos"]),
        ("Viajes del mes", f"{e['viajes_mes']:,}"),
        ("Viajes promedio por conductor activo", e["viajes_por_activo"] if e["viajes_por_activo"] is not None else "—"),
        ("Registros en proceso hoy", e["hoy"]["registro"]),
        ("Listos para conducir sin primer viaje (hoy)", e["hoy"]["listo"]),
        ("Casos de soporte pasados a Jesús", esc),
        ("Premios de Zona Este ganados / entregados", f"{prem['n'] or 0} / {prem['ent'] or 0}"),
    ]
    texto = (f"*DiDi Aliado Autorizado · Zona Este, Tijuana*\nReporte de {e['nombre_mes']}\n\n"
             + "\n".join(f"• {n}: {v}" for n, v in filas)
             + "\n\nTodos los registros se hacen en la app oficial de DiDi. No guardamos CURP, INE ni fotos de documentos."
             " Los premios son de Zona Este, con recursos propios.")
    return {"mes": mes, "nombre_mes": e["nombre_mes"], "filas": [{"nombre": n, "valor": v} for n, v in filas],
            "embudo": e["etapas"], "texto": texto}


# ---------- rutas ----------
@router.get("/admin/embudo")
def ver_embudo(mes: str | None = None, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    mes = _mes(mes)
    with db.conexion() as con:
        return {**embudo(con, mes), "campanas": campanas(con, mes)}


@router.get("/admin/reporte-didi")
def ver_reporte(mes: str | None = None, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        return reporte_didi(con, _mes(mes))


class Campana(BaseModel):
    mes: str = Field(pattern=r"^\d{4}-\d{2}$")
    nombre: str = Field(min_length=1, max_length=80)
    palabra: str = Field(default="", max_length=60)
    gasto: float = Field(default=0, ge=0, le=1_000_000)


@router.post("/admin/campanas")
def nueva_campana(c: Campana, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        con.execute("INSERT INTO campanas(mes, nombre, palabra, gasto, creado) VALUES (?,?,?,?,?)",
                    (c.mes, c.nombre.strip(), c.palabra.strip(), c.gasto, time.time()))
        return campanas(con, c.mes)


@router.delete("/admin/campanas/{cid}")
def borrar_campana(cid: int, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        f = con.execute("SELECT mes FROM campanas WHERE id=?", (cid,)).fetchone()
        if not f:
            raise HTTPException(404, "No existe esa campaña")
        con.execute("DELETE FROM campanas WHERE id=?", (cid,))
        return campanas(con, f["mes"])


class Cita(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    tel: str = Field(default="", max_length=20)
    cuando: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2})?$")
    tipo: str = Field(default="llamar")
    nota: str = Field(default="", max_length=300)


def _agenda(con) -> dict:
    hoy = date.today().isoformat()
    filas = [dict(f) for f in con.execute(
        "SELECT * FROM citas WHERE hecho IS NULL OR hecho>? ORDER BY hecho IS NOT NULL, cuando", (time.time() - 7 * 86400,))]
    for f in filas:
        f["tipo_nombre"] = TIPOS_CITA.get(f["tipo"], f["tipo"])
        f["cuando_dia"] = f["cuando"][:10]
        f["vencida"] = not f["hecho"] and f["cuando_dia"] < hoy
    pend = [f for f in filas if not f["hecho"]]
    return {"hoy": hoy, "tipos": TIPOS_CITA, "citas": filas,
            "para_hoy": len([f for f in pend if f["cuando_dia"] == hoy]),
            "vencidas": len([f for f in pend if f["vencida"]]), "pendientes": len(pend)}


@router.get("/admin/agenda")
def ver_agenda(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        return _agenda(con)


@router.post("/admin/agenda")
def nueva_cita(c: Cita, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    if c.tipo not in TIPOS_CITA:
        raise HTTPException(400, "Tipo de cita no válido")
    with db.conexion() as con:
        con.execute("INSERT INTO citas(tel, nombre, cuando, tipo, nota, creado) VALUES (?,?,?,?,?,?)",
                    (re.sub(r"\D", "", c.tel), c.nombre.strip(), c.cuando, c.tipo, c.nota.strip(), time.time()))
        return _agenda(con)


@router.post("/admin/agenda/{cid}/hecho")
def cita_hecha(cid: int, deshacer: bool = False, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        if not con.execute("SELECT 1 FROM citas WHERE id=?", (cid,)).fetchone():
            raise HTTPException(404, "No existe esa cita")
        con.execute("UPDATE citas SET hecho=? WHERE id=?", (None if deshacer else time.time(), cid))
        return _agenda(con)


@router.delete("/admin/agenda/{cid}")
def borrar_cita(cid: int, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM citas WHERE id=?", (cid,))
        return _agenda(con)
