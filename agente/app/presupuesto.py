"""Presupuesto semanal y avisos de avance a los choferes.

Reparto de lo que DiDi le paga al aliado cada semana:
  20 % premios para choferes · 50 % Jesús (de ahí paga renta, luz, agua, internet, volanteros y la página)
  20 % socio · 10 % publicidad en redes.
El fondo de premios del mes se compara con lo que costaría la dinámica según el ritmo de viajes de cada chofer.

Avisos de avance: al subir el reporte, Zoe le manda a cada chofer con viajes en el mes cuánto lleva y cuánto le
falta para su siguiente premio, una vez por semana y solo con plantilla aprobada (WA_PLANTILLA_AVANCE).
Quien responde BAJA deja de recibirlos.
"""
import calendar
import json
import logging
import os
import time
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Header
from pydantic import BaseModel

from . import db, herramientas, whatsapp
from .config import CFG
from .cuentas import lunes_de, mes_de_semana
from .equipo import _admin

log = logging.getLogger("presupuesto")
router = APIRouter()

REPARTO = [("premios", "Premios para choferes", 0.20), ("jesus", "Jesús (operación)", 0.50),
           ("socio", "Tu parte", 0.20), ("publicidad", "Publicidad en redes", 0.10)]
GASTOS = ["Renta de oficina", "Luz", "Agua", "Internet", "Volanteros", "Página web y mantenimiento"]
GASTOS_BASE = {g: (3000 if g.startswith("Página") else 0) for g in GASTOS}  # el único fijo: la página, $3,000 al mes
# Costo aproximado de cada premio en pesos (se ajusta en el panel)
COSTOS = {"Meta Plata": 200, "Meta Oro": 700, "Meta Élite": 1500, "Lealtad": 1500, "Gran premio": 3000}
SEMANAS_MES = 4.33

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pagos (semana TEXT PRIMARY KEY, pago REAL, creado REAL, desglose TEXT);
CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS avances (tel TEXT, semana TEXT, creado REAL, PRIMARY KEY (tel, semana));
CREATE TABLE IF NOT EXISTS sin_avisos (tel TEXT PRIMARY KEY, creado REAL);
"""


def iniciar():
    with db.conexion() as con:
        con.executescript(ESQUEMA)
        if "desglose" not in [c["name"] for c in con.execute("PRAGMA table_info(pagos)")]:
            con.execute("ALTER TABLE pagos ADD COLUMN desglose TEXT")


def guardar_pago(semana: str, pago: dict) -> None:
    """Pago de DiDi leído del "Cálculo Recompensa" (semana = lunes)."""
    iniciar()
    with db.conexion() as con:
        con.execute("INSERT OR REPLACE INTO pagos(semana, pago, creado, desglose) VALUES (?,?,?,?)",
                    (semana, round(pago["total"], 2), time.time(), json.dumps(pago)))


def _ajuste(con, clave: str, defecto: dict) -> dict:
    f = con.execute("SELECT valor FROM ajustes WHERE clave=?", (clave,)).fetchone()
    datos = dict(defecto)
    if f:
        datos.update({k: v for k, v in json.loads(f["valor"]).items() if k in defecto})
    return datos


# ---------- proyección de premios del mes ----------
def proyeccion(con, mes: str, costos: dict) -> dict:
    a, m = map(int, mes.split("-"))
    dias_mes = calendar.monthrange(a, m)[1]
    viajes, dias = defaultdict(int), defaultdict(int)
    for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana"):
        if mes_de_semana(f["corte"]) != mes:
            continue
        viajes[f["tel"]] += f["viajes"] or 0
        dias[f["tel"]] += max(1, min(7, (date.fromisoformat(f["corte"][:10]) - lunes_de(f["corte"])).days))
    altas = {f["tel"]: f["alta"] for f in con.execute("SELECT tel, alta FROM conductores")}
    conteo = {k: 0 for k in costos}
    ya = {k: 0 for k in costos}
    mejor = 0
    for tel, v in viajes.items():
        proy = round(v / dias[tel] * dias_mes) if dias[tel] else v
        mejor = max(mejor, proy)
        et = herramientas.etapa(altas.get(tel))
        metas = herramientas.METAS.get(et)
        if metas:
            for cuenta, total in ((conteo, proy), (ya, v)):
                nivel = next((n for umbral, n, _ in reversed(metas) if total >= umbral), None)
                if nivel in cuenta:
                    cuenta[nivel] += 1
        elif et == "Mes 7 en adelante" and dias[tel] and v / dias[tel] * 91 >= 2400:
            conteo["Lealtad"] += 1  # 2,400 viajes en 3 meses: se reparte en 3 meses
    if mejor >= 900:
        conteo["Gran premio"] = 1
    costo = sum(conteo[k] * costos[k] / (3 if k == "Lealtad" else 1) for k in conteo)
    return {"mes": mes, "dias_mes": dias_mes, "premios": conteo, "ganados_ya": ya, "costo_mes": round(costo),
            "choferes_con_viajes": len([t for t in viajes if viajes[t] > 0])}


@router.get("/admin/presupuesto")
def ver(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        ult = con.execute("SELECT MAX(corte) AS c FROM viajes_semana").fetchone()["c"]
        semana = lunes_de(ult).isoformat() if ult else (date.today() - timedelta(days=date.today().weekday())).isoformat()
        mes = mes_de_semana(ult) if ult else date.today().strftime("%Y-%m")
        costos = _ajuste(con, "costos", COSTOS)
        gastos = _ajuste(con, "gastos", GASTOS_BASE)
        filas = con.execute("SELECT semana, pago, desglose FROM pagos ORDER BY semana").fetchall()
        pagos = {f["semana"]: f["pago"] for f in filas}
        desgloses = {f["semana"]: json.loads(f["desglose"]) for f in filas if f["desglose"]}
        proy = proyeccion(con, mes, costos)
    # Se muestra la semana del último reporte; si DiDi aún no la paga, la última semana pagada
    if semana not in pagos and pagos:
        semana = max(pagos)
    pago = pagos.get(semana)
    del_mes = [p for s, p in pagos.items() if mes_de_semana((date.fromisoformat(s) + timedelta(days=1)).isoformat()) == mes]
    # Sin pagos del mes todavía: se estima con las últimas 4 semanas pagadas
    base = del_mes or list(pagos.values())[-4:]
    prom = sum(base) / len(base) if base else 0
    fondo_mes = round(prom * SEMANAS_MES * 0.20)
    gasto_mes = sum(gastos.values())
    reparto = [{"clave": k, "nombre": n, "porcentaje": p, "monto": round((pago or 0) * p)} for k, n, p in REPARTO]
    return {"semana": semana, "mes": mes, "pago": pago, "reparto": reparto, "desglose": desgloses.get(semana),
            "historial": [{"semana": s, "pago": p} for s, p in pagos.items()][-8:],
            "gastos": gastos, "gasto_mes": gasto_mes,
            "jesus_neto_semana": round((pago or 0) * 0.50 - gasto_mes / SEMANAS_MES) if pago else None,
            "costos": costos, "proyeccion": proy,
            "fondo_mes": fondo_mes, "semanas_capturadas_mes": len(del_mes),
            "fondo_estimado": not del_mes, "diferencia_mes": fondo_mes - proy["costo_mes"] if base else None}


class Cambios(BaseModel):
    semana: str | None = None
    pago: float | None = None
    gastos: dict[str, float] | None = None
    costos: dict[str, float] | None = None


@router.post("/admin/presupuesto")
def guardar(c: Cambios, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        if c.pago is not None and c.semana:
            lun = lunes_de((date.fromisoformat(c.semana[:10]) + timedelta(days=1)).isoformat()).isoformat()
            con.execute("INSERT OR REPLACE INTO pagos(semana, pago, creado) VALUES (?,?,?)", (lun, max(0, c.pago), time.time()))
        for clave, valores, base in (("gastos", c.gastos, GASTOS_BASE), ("costos", c.costos, COSTOS)):
            if valores is not None:
                limpio = {k: max(0, float(v)) for k, v in valores.items() if k in base}
                actual = _ajuste(con, clave, base)
                actual.update(limpio)
                con.execute("INSERT OR REPLACE INTO ajustes(clave, valor) VALUES (?,?)", (clave, json.dumps(actual)))
    return ver(x_admin_key)


# ---------- avisos de avance ----------
def variables_avance(tel: str) -> list[str] | None:
    """[nombre, lo que lleva, cuánto le falta, para qué] o None si no conviene mandarle aviso."""
    r = herramientas.consultar_mis_viajes(tel)
    if not r.get("encontrado"):
        return None
    nombre = (r.get("nombre") or "").capitalize() or "conductor"
    sig = r.get("siguiente_meta")
    if isinstance(sig, dict) and r["viajes_mes"] > 0:
        return [nombre, f"{r['viajes_mes']:,} viajes este mes", f"{sig['faltan']:,} viajes",
                f"la {sig['nombre']} y tu {sig['premio']}"]
    if isinstance(sig, str) and r["viajes_mes"] > 0:
        return [nombre, f"{r['viajes_mes']:,} viajes este mes", f"{max(0, 900 - r['viajes_mes']):,} viajes",
                "entrar al Gran premio del mes (1.er lugar, mínimo 900)"] if r["viajes_mes"] < 900 else None
    lea = r.get("lealtad")
    if lea and lea["viajes_ultimos_3_meses"] > 0 and lea["faltan"] > 0:
        return [nombre, f"{lea['viajes_ultimos_3_meses']:,} viajes en los últimos 3 meses", f"{lea['faltan']:,} viajes",
                "el premio Lealtad"]
    return None


def enviar_avances(forzar_semana: str | None = None) -> dict:
    """Manda el aviso de avance a cada chofer, máximo una vez por semana de DiDi."""
    if not CFG.plantilla_avance:
        return {"enviados": 0, "motivo": "Falta WA_PLANTILLA_AVANCE (plantilla aprobada por Meta)"}
    iniciar()
    with db.conexion() as con:
        ult = con.execute("SELECT MAX(corte) AS c FROM viajes_semana").fetchone()["c"]
        if not ult:
            return {"enviados": 0, "motivo": "Sin reporte"}
        semana = forzar_semana or lunes_de(ult).isoformat()
        tels = [f["tel"] for f in con.execute(
            """SELECT tel FROM conductores WHERE tel NOT IN (SELECT tel FROM sin_avisos)
               AND tel NOT IN (SELECT tel FROM avances WHERE semana=?)""", (semana,))]
    enviados = 0
    for tel in tels:
        v = variables_avance(tel)
        if not v:
            continue
        if whatsapp.enviar_plantilla(tel, CFG.plantilla_avance, v):
            enviados += 1
            with db.conexion() as con:
                con.execute("INSERT OR IGNORE INTO avances(tel, semana, creado) VALUES (?,?,?)", (tel, semana, time.time()))
    log.info("Avisos de avance enviados: %s", enviados)
    return {"enviados": enviados, "semana": semana}


def es_baja(texto: str) -> bool:
    return texto.strip().strip(".!¡").upper() in {"BAJA", "STOP", "ALTO"}


def dar_de_baja(tel: str) -> None:
    iniciar()
    with db.conexion() as con:
        con.execute("INSERT OR REPLACE INTO sin_avisos(tel, creado) VALUES (?,?)", (tel, time.time()))


def dar_de_alta(tel: str) -> None:
    iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM sin_avisos WHERE tel=?", (tel,))


@router.post("/admin/avances/enviar")
def admin_enviar(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return enviar_avances()


AVANCE_AUTO = os.getenv("AVANCE_AUTO", "1") not in ("0", "false", "no")
