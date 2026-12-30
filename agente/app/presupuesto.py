"""Presupuesto semanal y avisos de avance a los choferes.

Reparto de lo que DiDi le paga al aliado cada semana:
  20 % premios para choferes · 50 % Jesús (de ahí paga renta, luz, agua, internet, volanteros y la página)
  20 % socio · 10 % publicidad en redes.
El fondo de premios del mes se compara con lo que costaría la dinámica según el ritmo de viajes de cada chofer.

Avisos de avance: al subir el reporte, Gaxi le manda a cada chofer con viajes en el mes cuánto lleva y cuánto le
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
# Costos para proyectar el mes (se ajustan en el panel). El Premio Mayor sale de la escala de puntos.py.
COSTOS = {"Bienvenida": 200, "Valor del punto": 0.33, "Premios del año (apartado al mes)": 600}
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
        cols = [c["name"] for c in con.execute("PRAGMA table_info(pagos)")]
        for col in ("desglose", "archivo"):
            if col not in cols:
                con.execute(f"ALTER TABLE pagos ADD COLUMN {col} TEXT")


def _huella(pago: dict) -> str:
    return json.dumps({k: round(float(v), 2) for k, v in sorted(pago.items())})


def guardar_pago(semana: str, pago: dict, archivo: str = "") -> str | None:
    """Pago de DiDi leído del "Cálculo Recompensa" (semana = lunes). Si el mismo pago, con el mismo desglose, ya está
    guardado en otra semana, no se duplica: devuelve esa semana."""
    iniciar()
    with db.conexion() as con:
        for f in con.execute("SELECT semana, desglose FROM pagos WHERE semana<>? AND desglose IS NOT NULL", (semana,)):
            if _huella(json.loads(f["desglose"])) == _huella(pago):
                return f["semana"]
        con.execute("INSERT OR REPLACE INTO pagos(semana, pago, creado, desglose, archivo) VALUES (?,?,?,?,?)",
                    (semana, round(pago["total"], 2), time.time(), json.dumps(pago), (archivo or "")[:120]))
    return None


_MES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _sem(lunes: str) -> str:
    a, b = date.fromisoformat(lunes), date.fromisoformat(lunes) + timedelta(days=6)
    return f"{a.day} {_MES[a.month - 1]} al {b.day} {_MES[b.month - 1]}"


def revision(con) -> dict:
    """Busca reportes repetidos: el mismo pago guardado en dos semanas y semanas con los mismos viajes por chofer."""
    filas = [dict(f) for f in con.execute("SELECT semana, pago, creado, desglose, archivo FROM pagos ORDER BY semana")]
    viajes = defaultdict(dict)
    for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana"):
        viajes[lunes_de(f["corte"]).isoformat()][f["tel"]] = f["viajes"] or 0
    pagos, avisos = [], []
    for f in filas:
        d = json.loads(f["desglose"]) if f["desglose"] else None
        iguales = [g["semana"] for g in filas if g is not f and (
            (d and g["desglose"] and _huella(d) == _huella(json.loads(g["desglose"])))
            or (not (d and g["desglose"]) and g["pago"] == f["pago"] and f["pago"]))]
        v = viajes.get(f["semana"], {})
        p = {"semana": f["semana"], "pago": f["pago"], "bono_extra": (d or {}).get("bono_extra") or 0, "subido": f["creado"], "archivo": f["archivo"],
             "origen": "Excel" if d else "A mano", "viajes_semana": sum(v.values()), "choferes": len(v),
             "repetido_en": iguales, "sin_viajes": not v}
        pagos.append(p)
        if iguales and min(iguales) > f["semana"]:
            avisos.append(f"El pago de la semana del {_sem(f['semana'])} (${f['pago']:,.0f}) es idéntico al de la semana del "
                          f"{', '.join(map(_sem, iguales))}: "
                          "probablemente es el mismo Excel guardado dos veces. Quita el que no corresponde.")
    sem = sorted(viajes)
    viajes_rep = []
    for a, b in zip(sem, sem[1:]):
        va, vb = viajes[a], viajes[b]
        comunes = [t for t in va if t in vb and va[t] > 0]
        if len(comunes) >= 3 and sum(va[t] == vb[t] for t in comunes) >= 0.9 * len(comunes):
            viajes_rep.append({"semana": b, "igual_a": a, "choferes": len(comunes), "viajes": sum(vb.values())})
            avisos.append(f"Los viajes de la semana del {_sem(b)} son casi idénticos a los del {_sem(a)} ({len(comunes)} choferes con el mismo "
                          "número): parece el mismo reporte subido en otra semana.")
    dup = {x for p in pagos for x in p["repetido_en"] if x > p["semana"]}
    return {"pagos": pagos, "viajes_repetidos": viajes_rep, "avisos": avisos,
            "total_sin_repetidos": round(sum(p["pago"] or 0 for p in pagos if p["semana"] not in dup), 2)}


@router.get("/admin/presupuesto/revision")
def ver_revision(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        return revision(con)


@router.delete("/admin/presupuesto/pago/{semana}")
def quitar_pago(semana: str, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM pagos WHERE semana=?", (semana[:10],))
        return revision(con)


@router.post("/admin/presupuesto/reconteo")
def reconteo(x_admin_key: str | None = Header(default=None)):
    """Borra todos los pagos guardados para volver a contar desde cero con los Excel «Cálculo Recompensa» reales.
    No toca viajes, choferes ni premios."""
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        n = con.execute("DELETE FROM pagos").rowcount
        r = revision(con)
    return {**r, "borrados": n}


@router.delete("/admin/presupuesto/viajes/{semana}")
def quitar_viajes(semana: str, x_admin_key: str | None = Header(default=None)):
    """Quita los viajes de una semana subida por error (todos los choferes de esa semana)."""
    _admin(x_admin_key)
    iniciar()
    lun = date.fromisoformat(semana[:10])
    with db.conexion() as con:
        con.execute("DELETE FROM viajes_semana WHERE corte>? AND corte<=?", (lun.isoformat(), (lun + timedelta(days=7)).isoformat()))
        return revision(con)


def _ajuste(con, clave: str, defecto: dict) -> dict:
    f = con.execute("SELECT valor FROM ajustes WHERE clave=?", (clave,)).fetchone()
    datos = dict(defecto)
    if f:
        datos.update({k: v for k, v in json.loads(f["valor"]).items() if k in defecto})
    return datos


def _mes_de_pago(semana: str) -> str:
    """Mes al que se cuenta el pago de una semana: el de su jueves (igual que el mes de DiDi)."""
    return mes_de_semana((date.fromisoformat(semana) + timedelta(days=1)).isoformat())


def acumulado(pagos: dict[str, float], mes: str, desgloses: dict | None = None) -> dict:
    """Lo generado desde el primer pago capturado y lo del mes, repartido en las 4 partes."""
    rep = lambda total: [{"clave": k, "nombre": n, "porcentaje": p, "monto": round(total * p, 2)} for k, n, p in REPARTO]
    por_mes: dict[str, list[float]] = defaultdict(list)
    for s, p in sorted(pagos.items()):
        por_mes[_mes_de_pago(s)].append(p or 0)
    total = round(sum(p or 0 for p in pagos.values()), 2)
    del_mes = por_mes.get(mes, [])
    return {
        "desde": min(pagos) if pagos else None, "hasta": max(pagos) if pagos else None, "semanas": len(pagos),
        "total": total, "reparto": rep(total),
        "mes": {"mes": mes, "semanas": len(del_mes), "total": round(sum(del_mes), 2), "reparto": rep(sum(del_mes))},
        "depositos": [_deposito(s, p, (desgloses or {}).get(s)) for s, p in sorted(pagos.items(), reverse=True)],
        "por_mes": [{"mes": m, "semanas": len(v), "total": round(sum(v), 2),
                     "partes": {k: round(sum(v) * p, 2) for k, _, p in REPARTO}} for m, v in sorted(por_mes.items(), reverse=True)]}


def _deposito(semana: str, pago: float, d: dict | None) -> dict:
    """Un depósito semanal de DiDi con su desglose y cómo se reparte."""
    d = d or {}
    return {"semana": semana, "mes": _mes_de_pago(semana), "pago": round(pago or 0, 2),
            "por_ganancias": d.get("por_ganancias"), "bono_nuevos": d.get("bono_nuevos"),
            "nuevos": round(d["bono_nuevos"] / d["bono_por_conductor"]) if d.get("bono_nuevos") and d.get("bono_por_conductor") else 0,
            "multiplicador": d.get("multiplicador"), "bono_extra": d.get("bono_extra") or 0,
            "origen": "Excel" if d else "A mano",
            "partes": {k: round((pago or 0) * p, 2) for k, _, p in REPARTO}}


# ---------- proyección de premios del mes ----------
def proyeccion(con, mes: str, costos: dict) -> dict:
    """Lo que costarían los premios del mes al ritmo de viajes actual: puntos, constancia, Bienvenida,
    Premio Mayor (según los viajes del equipo) y el apartado para los premios del año."""
    from . import puntos as P
    a, m = map(int, mes.split("-"))
    dias_mes = calendar.monthrange(a, m)[1]
    viajes, dias, semanas = defaultdict(int), defaultdict(int), defaultdict(dict)
    for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana"):
        if mes_de_semana(f["corte"]) != mes:
            continue
        viajes[f["tel"]] += f["viajes"] or 0
        dias[f["tel"]] += max(1, min(7, (date.fromisoformat(f["corte"][:10]) - lunes_de(f["corte"])).days))
        semanas[f["tel"]][lunes_de(f["corte"])] = semanas[f["tel"]].get(lunes_de(f["corte"]), 0) + (f["viajes"] or 0)
    altas = {f["tel"]: f["alta"] for f in con.execute("SELECT tel, alta FROM conductores")}
    cortes = sorted({s for w in semanas.values() for s in w})
    conteo = {"Puntos": 0, "Constancia": 0, "Bienvenida": 0, "Premio mayor": 0}
    ya = dict(conteo)
    total_proy = 0
    for tel, v in viajes.items():
        ritmo = v / dias[tel] if dias[tel] else 0
        proy = round(ritmo * dias_mes) if dias[tel] else v
        total_proy += proy
        conteo["Puntos"] += proy
        ya["Puntos"] += v
        if cortes and all(semanas[tel].get(s, 0) >= P.CONSTANCIA_VIAJES for s in cortes):
            conteo["Constancia"] += 1
        alta = herramientas._fecha_alta(altas.get(tel))
        vence = alta + timedelta(days=herramientas.BIENVENIDA_DIAS) if alta else None
        b = herramientas.bienvenida(con, tel, altas.get(tel), vence) if vence else None
        if b and vence.strftime("%Y-%m") == mes:
            if b["ganado"]:
                ya["Bienvenida"] += 1
            if b["ganado"] or ritmo * herramientas.BIENVENIDA_DIAS >= herramientas.BIENVENIDA_VIAJES:
                conteo["Bienvenida"] += 1
        if proy >= P.MAYOR_VIAJES:
            conteo["Premio mayor"] = 1
        if v >= P.MAYOR_VIAJES:
            ya["Premio mayor"] = 1
    punto = costos.get("Valor del punto", 0.33)
    mayor = P.monto_mayor(total_proy)
    costo = (conteo["Puntos"] * punto + conteo["Constancia"] * P.CONSTANCIA_PUNTOS * punto
             + conteo["Bienvenida"] * costos.get("Bienvenida", 200) + conteo["Premio mayor"] * mayor
             + costos.get("Premios del año (apartado al mes)", 0))
    return {"mes": mes, "dias_mes": dias_mes, "premios": conteo, "ganados_ya": ya, "costo_mes": round(costo),
            "viajes_equipo_proyectados": total_proy, "premio_mayor_monto": mayor,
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
            "acumulado": acumulado(pagos, mes, desgloses),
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
    bien = r.get("bienvenida")
    if bien and not bien["ganado"] and bien["dias_restantes"] > 0:
        return [nombre, f"{bien['viajes']:,} viajes desde tu alta", f"{bien['faltan']:,} viajes en {bien['dias_restantes']} días",
                "tu premio de Bienvenida (lavado completo de regalo)"]
    mes, pm, pts = r["viajes_mes"], r["premio_mayor"], r["puntos"]
    if mes >= 600 and pm["faltan"] > 0 and not pm["alguien_ya_llego"]:
        return [nombre, f"{mes:,} viajes este mes", f"{pm['faltan']:,} viajes",
                f"ser el primero en llegar a {pm['meta']} y ganar el Premio Mayor (${pm['premio_hoy']:,} en servicio para tu auto)"]
    sig = pts["siguiente"]
    if sig and pts["saldo"] > 0:
        return [nombre, f"{pts['saldo']:,} puntos", f"{sig['faltan']:,} puntos", f"tu {sig['premio'].lower()}"]
    return None


def _corto(premio: str) -> str:
    """'Premio Oro: cambio de aceite…' → 'cambio de aceite…'"""
    return premio.split(": ", 1)[-1]


def enviar_avances(forzar_semana: str | None = None) -> dict:
    """Manda el aviso de avance a cada chofer, máximo una vez por semana de DiDi."""
    from . import plantillas
    plantilla = plantillas.activa("avance")
    if not plantilla:
        return {"enviados": 0, "motivo": "Meta todavía no aprueba la plantilla de avance (créala en Recordatorios → Plantillas de WhatsApp)"}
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
        if whatsapp.enviar_plantilla(tel, plantilla, v):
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
