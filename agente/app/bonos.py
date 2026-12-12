"""Bonos de la alianza: el programa de 12 semanas que DiDi le paga al aliado (Jesús).

Cada semana DiDi mide tres cosas (hoja General del reporte):
- DFT: nuevos conductores y recuperados con primer viaje (meta 8, pesa 40%)
- % de conductores con al menos 1 viaje en la semana (meta 86%, pesa 40%)
- Viajes por conductor (meta 39, pesa 20%)

Los bonos:
- Mes 1 (S1 a S4): por semana, según los DFT de esa semana.
- Mes 2 (S5 a S8): DFT acumulados en las 4 semanas.
- Mes 3 (S9 a S12): retención y productividad del mes. Se toman como el promedio de las semanas 9 a 12 del
  cumplimiento de "% con al menos 1 viaje" (retención) y de "viajes por conductor" (productividad),
  que son las dos filas que DiDi lleva en su tabla de semanas.

De cada reporte que se sube se guarda el resumen de su semana. Jesús puede capturar a mano lo que diga la hoja
de DiDi (sirve para semanas viejas o si algún dato no cuadra); lo capturado a mano manda sobre lo calculado.
"""
import json
import math
import time
from datetime import date, timedelta

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import db
from .cuentas import lunes_de
from .equipo import _admin

router = APIRouter()

ESQUEMA = """
CREATE TABLE IF NOT EXISTS bono_semanas (
  lunes TEXT PRIMARY KEY, corte TEXT, dft REAL, dft_meta REAL, pct REAL, pct_meta REAL, vpc REAL, vpc_meta REAL,
  c_dft REAL, c_pct REAL, c_vpc REAL, total REAL, conductores INTEGER, con_viajes INTEGER, viajes INTEGER, creado REAL);
"""

METAS = {"dft": 8, "pct": 0.86, "vpc": 39}
PESOS = {"dft": 0.4, "pct": 0.4, "vpc": 0.2}
SEMANAS = 12
# Tabla de bonos (MXN). tipo: semana = DFT de esa semana; acumulado = DFT sumados en el bloque;
# retencion = promedio del bloque de los cumplimientos de retención y productividad.
TABLA = [
    {"mes": 1, "semanas": [1], "tipo": "semana", "n1": {"dft": 2, "pago": 2500}, "n2": {"dft": 4, "pago": 5000}},
    {"mes": 1, "semanas": [2], "tipo": "semana", "n1": {"dft": 4, "pago": 5000}, "n2": {"dft": 6, "pago": 7500}},
    {"mes": 1, "semanas": [3], "tipo": "semana", "n1": {"dft": 4, "pago": 5000}, "n2": {"dft": 8, "pago": 10000}},
    {"mes": 1, "semanas": [4], "tipo": "semana", "n1": {"dft": 4, "pago": 5000}, "n2": {"dft": 8, "pago": 10000}},
    {"mes": 2, "semanas": [5, 6, 7, 8], "tipo": "acumulado", "n1": {"dft": 20, "pago": 15000, "texto": "19-20 DFTs en 4 semanas"},
     "n2": {"dft": 32, "pago": 30000}},
    {"mes": 3, "semanas": [9, 10, 11, 12], "tipo": "retencion", "n1": {"ret": 0.75, "prod": 0.5, "pago": 20000},
     "n2": {"ret": 0.9, "prod": 0.9, "pago": 30000}},
]


def iniciar():
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def _ajustes(con) -> dict:
    f = con.execute("SELECT valor FROM ajustes WHERE clave='bonos'").fetchone()
    a = {"inicio": None, "manual": {}}
    if f:
        a.update(json.loads(f["valor"]))
    return a


def _guardar_ajustes(con, a: dict) -> None:
    con.execute("INSERT OR REPLACE INTO ajustes(clave, valor) VALUES ('bonos', ?)", (json.dumps(a),))


def _cual(nombre: str) -> str | None:
    n = nombre.lower()
    if "total cumplimiento" in n:
        return "total"
    if "primer viaje" in n or "recuperad" in n:
        return "dft"
    if "al menos 1 viaje" in n or "al menos un viaje" in n:
        return "pct"
    if "viajes por conductor" in n:
        return "vpc"
    return None


def _frac(x):
    """DiDi a veces manda 70.8 y a veces 0.708: todo a fracción."""
    if x is None:
        return None
    return x / 100 if x > 1.5 else x


def guardar_kpis(corte: str, kpis: list[dict], conductores: list[dict], totales: dict | None = None) -> None:
    """Guarda el resumen de la semana del reporte (el más nuevo de la semana reemplaza al anterior)."""
    k = {}
    for x in kpis or []:
        c = _cual(x.get("nombre", ""))
        if c and c not in k:
            k[c] = x
    if not k:
        return
    iniciar()
    fila = {"lunes": lunes_de(corte).isoformat(), "corte": corte}
    for c in ("dft", "pct", "vpc"):
        x = k.get(c)
        if not x:
            fila.update({c: None, c + "_meta": None, "c_" + c: None})
            continue
        act, meta = x.get("actual"), x.get("meta")
        if c == "pct":
            act, meta = _frac(act), _frac(meta)
        cum = _frac(x.get("cumplimiento"))
        if cum is None and meta:
            cum = (act or 0) / meta
        fila.update({c: act, c + "_meta": meta, "c_" + c: cum})
    fila["total"] = _frac(k["total"]["actual"]) if "total" in k else None
    validos = [c for c in conductores or [] if not any(p in (c.get("estatus") or "").lower() for p in ("otra ciudad", "no valido", "potencial"))]
    fila.update(totales or {"conductores": len(validos), "con_viajes": sum(1 for c in validos if c.get("viajes")),
                            "viajes": sum(c.get("viajes") or 0 for c in validos)})
    fila["creado"] = time.time()
    with db.conexion() as con:
        prev = con.execute("SELECT corte FROM bono_semanas WHERE lunes=?", (fila["lunes"],)).fetchone()
        if prev and prev["corte"] and prev["corte"] > corte:
            return
        cols = ",".join(fila)
        con.execute(f"INSERT OR REPLACE INTO bono_semanas({cols}) VALUES ({','.join('?' * len(fila))})", tuple(fila.values()))


def _total(c_dft, c_pct, c_vpc) -> float | None:
    if None in (c_dft, c_pct, c_vpc):
        return None
    return c_dft * PESOS["dft"] + c_pct * PESOS["pct"] + c_vpc * PESOS["vpc"]


def _bloque(n: int) -> dict:
    return next(b for b in TABLA if n in b["semanas"])


def _nivel(b: dict, val) -> tuple[int, int]:
    """(nivel alcanzado 0/1/2, pago)."""
    if b["tipo"] == "retencion":
        ret, prod = val
        if ret is None or prod is None:
            return 0, 0
        for k, nv in (("n2", 2), ("n1", 1)):
            if ret >= b[k]["ret"] - 1e-9 and prod >= b[k]["prod"] - 1e-9:
                return nv, b[k]["pago"]
        return 0, 0
    for k, nv in (("n2", 2), ("n1", 1)):
        if (val or 0) >= b[k]["dft"]:
            return nv, b[k]["pago"]
    return 0, 0


def _rellenar_ultimo(con) -> None:
    """Reportes subidos antes de esta función: toma el último resumen oficial que guardó el seguimiento del día."""
    try:
        meta = {f["clave"]: f["valor"] for f in con.execute("SELECT * FROM dia_meta")}
        kpis = [dict(f) for f in con.execute("SELECT nombre, actual, meta, cumplimiento FROM dia_kpis ORDER BY orden")]
    except Exception:
        return
    corte = meta.get("corte")
    if not corte or not kpis or con.execute("SELECT 1 FROM bono_semanas WHERE lunes=?", (lunes_de(corte).isoformat(),)).fetchone():
        return
    tot = {"conductores": int(meta.get("conductores") or 0), "con_viajes": int(meta.get("con_viajes") or 0), "viajes": int(meta.get("viajes") or 0)}
    con.commit()
    guardar_kpis(corte, kpis, [], tot)


def calculadas(con) -> dict[str, dict]:
    """Semanas sin resumen de DiDi: se estiman con los viajes de cada chofer que ya están en el servidor."""
    por_tel: dict[str, dict[str, int]] = {}
    ult: dict[str, str] = {}
    for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana"):
        lun = lunes_de(f["corte"]).isoformat()
        por_tel.setdefault(f["tel"], {})
        por_tel[f["tel"]][lun] = por_tel[f["tel"]].get(lun, 0) + (f["viajes"] or 0)
        ult[lun] = max(ult.get(lun, ""), f["corte"])
    origen = {f["tel"]: (f["origen"], f["alta"]) for f in con.execute("SELECT tel, origen, alta FROM conductores")}
    out = {}
    for lun in ult:
        fin = (date.fromisoformat(lun) + timedelta(days=7)).isoformat()
        en = [t for t, sem in por_tel.items() if lun in sem]
        viajes = sum(por_tel[t][lun] for t in en)
        activos = sum(1 for t in en if por_tel[t][lun] > 0)
        dft = 0
        for t in en:
            if por_tel[t][lun] <= 0:
                continue
            o, alta = origen.get(t, (None, None))
            # Nuevo: su primer viaje cae en esta semana. Recuperado: vuelve sin viajes en las 4 semanas anteriores.
            if o == "Nuevo" and alta and lunes_de((date.fromisoformat(alta[:10]) + timedelta(days=1)).isoformat()).isoformat() == lun:
                dft += 1
            elif o == "Recuperado" and not any(v for k, v in por_tel[t].items()
                                               if (date.fromisoformat(lun) - timedelta(days=28)).isoformat() <= k < lun and v > 0):
                dft += 1
        pct = activos / len(en) if en else 0
        vpc = viajes / activos if activos else 0
        c = {"dft": dft, "c_dft": dft / METAS["dft"], "pct": pct, "c_pct": pct / METAS["pct"], "vpc": round(vpc, 1),
             "c_vpc": vpc / METAS["vpc"], "corte": ult[lun]}
        c["total"] = _total(c["c_dft"], c["c_pct"], c["c_vpc"])
        out[lun] = {**c, "conductores": len(en), "con_viajes": activos, "viajes": viajes, "pct_meta": METAS["pct"], "vpc_meta": METAS["vpc"]}
    return out


def estado(hoy: date | None = None) -> dict:
    iniciar()
    with db.conexion() as con:
        _rellenar_ultimo(con)
    with db.conexion() as con:
        calc = calculadas(con)
        a = _ajustes(con)
        filas = {f["lunes"]: dict(f) for f in con.execute("SELECT * FROM bono_semanas")}
        ult = con.execute("SELECT MAX(corte) c FROM viajes_semana").fetchone()["c"]
    ult = max([ult or ""] + [f["corte"] or "" for f in filas.values()]) or None
    lun_act = lunes_de(ult) if ult else None
    if not a["inicio"]:
        return {"configurado": False, "tabla": TABLA, "metas": METAS, "pesos": PESOS, "corte": ult,
                "semana_datos": lun_act.isoformat() if lun_act else None}
    ini = date.fromisoformat(a["inicio"])
    n_act = ((lun_act - ini).days // 7 + 1) if lun_act else 0
    semanas = []
    for n in range(1, SEMANAS + 1):
        lun = ini + timedelta(days=7 * (n - 1))
        f = filas.get(lun.isoformat())
        m = a["manual"].get(str(n))
        s = {"n": n, "lunes": lun.isoformat(), "en_curso": n == n_act, "futura": n > n_act, "fuente": None,
             "dft": None, "c_pct": None, "c_vpc": None, "c_dft": None, "total": None}
        if f:
            s.update({k: f[k] for k in ("dft", "c_dft", "c_pct", "c_vpc", "total", "pct", "vpc", "corte")})
            s["fuente"] = "didi"
        elif lun.isoformat() in calc:
            x = calc[lun.isoformat()]
            s.update({k: x[k] for k in ("dft", "c_dft", "c_pct", "c_vpc", "total", "pct", "vpc", "corte")})
            s["fuente"] = "calculado"
        if m:
            s.update({k: m[k] for k in ("dft", "c_pct", "c_vpc") if m.get(k) is not None})
            s["fuente"] = "manual"
            s["c_dft"] = s["dft"] / METAS["dft"] if s["dft"] is not None else None
            s["total"] = _total(s["c_dft"], s["c_pct"], s["c_vpc"])
        if s["total"] is None:
            s["total"] = _total(s["c_dft"], s["c_pct"], s["c_vpc"])
        semanas.append(s)
    bloques = []
    for b in TABLA:
        ss = [semanas[n - 1] for n in b["semanas"]]
        con_dato = [s for s in ss if s["fuente"]]
        cerrado = all(not s["en_curso"] and not s["futura"] for s in ss)
        x = {"mes": b["mes"], "semanas": b["semanas"], "tipo": b["tipo"], "n1": b["n1"], "n2": b["n2"], "cerrado": cerrado,
             "actual": n_act in b["semanas"], "futuro": all(s["futura"] for s in ss)}
        if b["tipo"] in ("semana", "acumulado"):
            val = sum(s["dft"] or 0 for s in con_dato)
            x["valor"] = val
            x["faltan_n1"] = max(0, b["n1"]["dft"] - val)
            x["faltan_n2"] = max(0, b["n2"]["dft"] - val)
            if b["tipo"] == "acumulado":
                restantes = sum(1 for s in ss if s["en_curso"] or s["futura"])
                x["restantes"] = restantes
                x["por_semana_n1"] = math.ceil(x["faltan_n1"] / restantes) if restantes else None
                x["por_semana_n2"] = math.ceil(x["faltan_n2"] / restantes) if restantes else None
        else:
            rets = [s["c_pct"] for s in con_dato if s["c_pct"] is not None]
            prods = [s["c_vpc"] for s in con_dato if s["c_vpc"] is not None]
            ret = sum(rets) / len(rets) if rets else None
            prod = sum(prods) / len(prods) if prods else None
            val = (ret, prod)
            x["valor"] = {"ret": ret, "prod": prod, "semanas_con_dato": len(con_dato)}
            # Promedio que necesitan las semanas que faltan (cuenta la semana en curso como pendiente)
            cerradas = [s for s in ss if s["fuente"] and not s["en_curso"] and not s["futura"]]
            pend = len(ss) - len(cerradas)
            sr = sum(s["c_pct"] or 0 for s in cerradas)
            sp = sum(s["c_vpc"] or 0 for s in cerradas)
            for k in ("n1", "n2"):
                x["necesita_" + k] = None if not pend else {
                    "ret": max(0, b[k]["ret"] * len(ss) - sr) / pend, "prod": max(0, b[k]["prod"] * len(ss) - sp) / pend}
        x["nivel"], x["pago"] = _nivel(b, val)
        bloques.append(x)
    ganado = sum(b["pago"] for b in bloques if b["cerrado"])
    en_juego = sum(b["pago"] for b in bloques if not b["cerrado"] and not b["futuro"])
    act = semanas[n_act - 1] if 1 <= n_act <= SEMANAS else None
    return {"configurado": True, "inicio": a["inicio"], "semana_actual": n_act, "corte": ult, "tabla": TABLA,
            "metas": METAS, "pesos": PESOS, "semanas": semanas, "bloques": bloques, "ganado": ganado, "en_juego": en_juego,
            "maximo": sum(b["n2"]["pago"] for b in TABLA),
            "faltan": faltan_semana(act, filas.get(act["lunes"]) or calc.get(act["lunes"]) if act else None, ult)}


def faltan_semana(s: dict | None, f: dict | None, corte: str | None) -> dict | None:
    """Lo que falta esta semana para llegar al 100% en cada indicador, en números que Jesús puede perseguir."""
    if not s or not s["fuente"]:
        return None
    dias = 7
    if corte:
        dias = max(1, min(7, (date.fromisoformat(corte[:10]) - lunes_de(corte)).days))
    out = {"dias_con_datos": dias, "dias_restantes": 7 - dias, "indicadores": []}
    f = f or {}
    dft = s["dft"] or 0
    out["indicadores"].append({"clave": "dft", "titulo": "Nuevos y recuperados con primer viaje (DFT)", "actual": dft, "meta": METAS["dft"],
                               "cumplimiento": s["c_dft"], "peso": PESOS["dft"], "faltan": max(0, math.ceil(METAS["dft"] - dft)),
                               "unidad": "DFT", "puntos_por_unidad": PESOS["dft"] / METAS["dft"]})
    pct, pmeta, base = f.get("pct"), f.get("pct_meta") or METAS["pct"], f.get("conductores") or 0
    if pct is None and s["c_pct"] is not None:
        pct = s["c_pct"] * pmeta
    # Con el % que da DiDi (su forma de contar) por el número de choferes del reporte
    falt_ch = max(0, math.ceil((pmeta - pct) * base - 1e-9)) if base and pct is not None else None
    out["indicadores"].append({"clave": "pct", "titulo": "Choferes con al menos 1 viaje en la semana", "actual": pct, "meta": pmeta,
                               "cumplimiento": s["c_pct"], "peso": PESOS["pct"], "faltan": falt_ch, "unidad": "choferes",
                               "base": base, "puntos_por_unidad": (PESOS["pct"] / pmeta / base) if base else None})
    vpc, vmeta, viajes = f.get("vpc"), f.get("vpc_meta") or METAS["vpc"], f.get("viajes") or 0
    if vpc is None and s["c_vpc"] is not None:
        vpc = s["c_vpc"] * vmeta
    divisor = viajes / vpc if vpc and viajes else None  # el divisor que usa DiDi (conductores que cuenta)
    falt_v = max(0, math.ceil((vmeta - (vpc or 0)) * divisor)) if divisor else None
    out["indicadores"].append({"clave": "vpc", "titulo": "Viajes por conductor", "actual": vpc, "meta": vmeta, "cumplimiento": s["c_vpc"],
                               "peso": PESOS["vpc"], "faltan": falt_v, "unidad": "viajes", "divisor": round(divisor) if divisor else None,
                               "puntos_por_unidad": (PESOS["vpc"] / vmeta / divisor) if divisor else None})
    return out


# ---------- rutas ----------
@router.get("/admin/bonos")
def ver(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return estado()


class Inicio(BaseModel):
    semana_actual: int = Field(ge=1, le=SEMANAS)


@router.post("/admin/bonos/inicio")
def poner_inicio(i: Inicio, x_admin_key: str | None = Header(default=None)):
    """Jesús dice qué semana del programa es la de los datos más recientes y de ahí se saca la fecha de la S1."""
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        _rellenar_ultimo(con)
    with db.conexion() as con:
        ult = con.execute("SELECT MAX(corte) c FROM viajes_semana").fetchone()["c"] or \
            con.execute("SELECT MAX(corte) c FROM bono_semanas").fetchone()["c"]
        if not ult:
            raise HTTPException(400, "Primero sube un reporte de DiDi")
        a = _ajustes(con)
        a["inicio"] = (lunes_de(ult) - timedelta(days=7 * (i.semana_actual - 1))).isoformat()
        _guardar_ajustes(con, a)
    return estado()


class Manual(BaseModel):
    dft: float | None = Field(default=None, ge=0, le=1000)
    c_pct: float | None = Field(default=None, ge=0, le=5)
    c_vpc: float | None = Field(default=None, ge=0, le=5)


@router.post("/admin/bonos/semana/{n}")
def capturar(n: int, m: Manual, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    if not 1 <= n <= SEMANAS:
        raise HTTPException(400, "Semana inválida")
    iniciar()
    with db.conexion() as con:
        a = _ajustes(con)
        if all(v is None for v in m.model_dump().values()):
            a["manual"].pop(str(n), None)
        else:
            a["manual"][str(n)] = m.model_dump()
        _guardar_ajustes(con, a)
    return estado()
