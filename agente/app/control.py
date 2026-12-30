"""Centro de mando: notas por chofer, alertas semanales, meta del mes y "¿a quién llamo hoy?".

- Notas: lo que el equipo sabe de cada persona ("carro en taller"). Gaxi las lee como contexto.
- Alertas: compara la semana actual (proporcional a los días con datos) contra la anterior.
- Meta del mes: primeros viajes, choferes con viajes y viajes del mes, con proyección al ritmo actual.
- Prioridad: a quién contactar primero según el dinero en juego para el aliado; con IA, además, la razón
  de cada uno y un mensaje sugerido. Nada se envía solo: Jesús revisa y manda.
"""
import calendar
import json
import logging
import re
import time
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import db, herramientas, motivos, plantillas, validacion, presupuesto, recordatorios, seguimiento
from .config import CFG
from .cuentas import lunes_de, mes_de_semana
from .equipo import _admin

log = logging.getLogger("control")
router = APIRouter()
DIA = 86400

ESQUEMA = """
CREATE TABLE IF NOT EXISTS notas (id INTEGER PRIMARY KEY AUTOINCREMENT, tel TEXT NOT NULL, texto TEXT NOT NULL, creado REAL);
CREATE INDEX IF NOT EXISTS ix_notas_tel ON notas(tel, id);
"""

METAS_BASE = {"primeros": 10, "activos": 40, "viajes": 4000}
BONO_BASE = 550       # bono de DiDi por conductor nuevo con primer viaje (se toma del último pago si existe)
VIAJE_BASE = 4.0      # lo que deja cada viaje al aliado en pesos (se calcula del último pago si existe)
# Probabilidad aproximada de que el contacto se convierta, por grupo
PROB = {"listo": 0.8, "registro": 0.5, "rechazado": 0.35, "sin_empezar": 0.2, "recuperar": 0.3}


def iniciar():
    seguimiento.iniciar()
    recordatorios.iniciar()
    motivos.iniciar()
    presupuesto.iniciar()
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def _tel(tel: str) -> str:
    tel = "".join(c for c in tel if c.isdigit())[-10:]
    if len(tel) != 10:
        raise HTTPException(400, "Celular inválido")
    return tel


def _dias(corte: str) -> int:
    return max(1, min(7, (date.fromisoformat(corte[:10]) - lunes_de(corte)).days))


# ---------- notas ----------
def notas_de(tel: str, limite: int = 20) -> list[dict]:
    iniciar()
    with db.conexion() as con:
        return [dict(f) for f in con.execute("SELECT id, texto, creado FROM notas WHERE tel=? ORDER BY id DESC LIMIT ?",
                                             (tel, limite))]


def agregar_nota(tel: str, texto: str) -> dict:
    iniciar()
    with db.conexion() as con:
        cur = con.execute("INSERT INTO notas(tel, texto, creado) VALUES (?,?,?)", (tel, texto.strip()[:500], time.time()))
        return {"id": cur.lastrowid}


# ---------- historial por semana ----------
def _semanas(con) -> tuple[list[str], dict[str, dict[str, int]], str | None]:
    """(lunes de cada semana, viajes por tel y semana, último corte)."""
    por_tel: dict[str, dict[str, int]] = defaultdict(dict)
    lunes = set()
    ult = None
    for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana"):
        lun = lunes_de(f["corte"]).isoformat()
        lunes.add(lun)
        por_tel[f["tel"]][lun] = por_tel[f["tel"]].get(lun, 0) + (f["viajes"] or 0)
        ult = max(ult or f["corte"], f["corte"])
    return sorted(lunes), por_tel, ult


def alertas(con) -> dict:
    """Quién dejó de manejar, quién bajó, quién volvió y quién hizo su primer viaje, contra la semana pasada."""
    semanas, por_tel, ult = _semanas(con)
    vacio = {"semana": None, "dias": 0, "dejo": [], "bajo": [], "volvio": [], "primero": []}
    if not ult or len(semanas) < 1:
        return vacio
    act = lunes_de(ult).isoformat()
    ant = (lunes_de(ult) - timedelta(days=7)).isoformat()
    dias = _dias(ult)
    nombres, altas = {}, {}
    for f in con.execute("SELECT tel, nombre, origen, alta FROM conductores"):
        nombres[f["tel"]] = f["nombre"]
        if f["origen"] == "Nuevo" and f["alta"]:
            altas[f["tel"]] = f["alta"][:10]
    fin = (lunes_de(ult) + timedelta(days=7)).isoformat()
    out = {**vacio, "semana": act, "dias": dias}
    for tel, sem in por_tel.items():
        ahora, antes = sem.get(act), sem.get(ant, 0)
        if ahora is None:
            continue
        esperado = antes * dias / 7
        previas = [v for s, v in sem.items() if s < act]
        x = {"tel": tel, "nombre": nombres.get(tel, ""), "antes": antes, "ahora": ahora}
        if ahora > 0 and act <= altas.get(tel, "") < fin:  # su primer viaje fue esta semana
            out["primero"].append(x)
        elif ahora == 0 and antes >= 5 and dias >= 3:
            out["dejo"].append(x)
        elif ahora > 0 and antes == 0 and any(previas):
            out["volvio"].append(x)
        elif antes >= 14 and dias >= 3 and 0 < ahora < esperado * 0.5:
            out["bajo"].append(x)
    for k in ("dejo", "bajo", "volvio", "primero"):
        out[k].sort(key=lambda x: -x["antes"] if k in ("dejo", "bajo") else -x["ahora"])
    return out


# ---------- meta del mes ----------
def metas(con) -> dict:
    return presupuesto._ajuste(con, "metas", METAS_BASE)


def avance(con, metas_: dict) -> dict:
    semanas, por_tel, ult = _semanas(con)
    if not ult:
        return {"mes": None}
    mes = mes_de_semana(ult)
    a, m = map(int, mes.split("-"))
    # El mes de DiDi son las semanas (lunes a domingo) cuyo jueves cae en el mes: 4 o 5 semanas completas
    jue = date(a, m, 1) + timedelta(days=(3 - date(a, m, 1).weekday()) % 7)
    ini = jue - timedelta(days=3)
    ult_jue = date(a, m, calendar.monthrange(a, m)[1])
    ult_jue -= timedelta(days=(ult_jue.weekday() - 3) % 7)
    dias_mes = (ult_jue + timedelta(days=4) - ini).days
    ultimo_dato = date.fromisoformat(ult[:10]) - timedelta(days=1)
    corridos = max(1, min(dias_mes, (ultimo_dato - ini).days + 1))
    viajes = activos = 0
    for tel, sem in por_tel.items():
        v = sum(n for s, n in sem.items() if mes_de_semana((date.fromisoformat(s) + timedelta(days=1)).isoformat()) == mes)
        viajes += v
        activos += v > 0
    primeros = con.execute("SELECT COUNT(*) n FROM conductores WHERE origen='Nuevo' AND substr(alta,1,7)=?", (mes,)).fetchone()["n"]
    fila = lambda clave, titulo, actual, proyectar: {
        "clave": clave, "titulo": titulo, "actual": actual, "meta": metas_[clave],
        "proyeccion": round(actual / corridos * dias_mes) if proyectar else actual}
    return {"mes": mes, "dias_mes": dias_mes, "dias_corridos": corridos, "desde": ini.isoformat(),
            "hasta": (ini + timedelta(days=dias_mes - 1)).isoformat(), "indicadores": [
        fila("primeros", "Nuevos con primer viaje", primeros, True),
        fila("activos", "Choferes con viajes", activos, False),
        fila("viajes", "Viajes del mes", viajes, True)]}


def historial(con, n: int = 8) -> list[dict]:
    semanas, por_tel, _ = _semanas(con)
    out = []
    for s in semanas[-n:]:
        vals = [sem.get(s, 0) for sem in por_tel.values() if s in sem]
        out.append({"semana": s, "viajes": sum(vals), "activos": sum(1 for v in vals if v > 0)})
    return out


# ---------- comparativo semana contra semana ----------
def comparativo(con, n: int = 6) -> dict:
    """Indicadores de cada semana con datos. La semana en curso trae los días con datos para compararla en proporción."""
    semanas, por_tel, ult = _semanas(con)
    if not ult:
        return {"semanas": []}
    altas = {}
    for f in con.execute("SELECT tel, alta FROM conductores WHERE origen='Nuevo' AND alta IS NOT NULL"):
        altas[f["tel"]] = lunes_de((date.fromisoformat(f["alta"][:10]) + timedelta(days=1)).isoformat()).isoformat()
    pagos = {f["semana"]: f["pago"] for f in con.execute("SELECT semana, pago FROM pagos")}
    act = lunes_de(ult).isoformat()
    out = []
    for s in semanas[-(n + 1):]:
        ant = (date.fromisoformat(s) - timedelta(days=7)).isoformat()
        en = [t for t, sem in por_tel.items() if s in sem]
        viajes = sum(por_tel[t][s] for t in en)
        activos = sum(1 for t in en if por_tel[t][s] > 0)
        volvieron = sum(1 for t in en if por_tel[t][s] > 0 and por_tel[t].get(ant, 0) == 0
                        and any(v for k, v in por_tel[t].items() if k < ant))
        dejaron = sum(1 for t, sem in por_tel.items() if sem.get(ant, 0) > 0 and sem.get(s, 0) == 0 and s in sem)
        out.append({"semana": s, "en_curso": s == act, "dias": _dias(ult) if s == act else 7,
                    "conductores": len(en), "activos": activos, "pct_activos": round(activos / len(en), 3) if en else 0,
                    "viajes": viajes, "por_conductor": round(viajes / activos, 1) if activos else 0,
                    "nuevos": sum(1 for t, l in altas.items() if l == s), "volvieron": volvieron, "dejaron": dejaron,
                    "pago": pagos.get(s)})
    # Cuántos choferes hicieron cuántos viajes en la última semana completa (o la única que haya)
    cerradas = [x for x in out if not x["en_curso"]] or out
    ref = cerradas[-1]["semana"] if cerradas else None
    rangos = [("0", 0, 0), ("1-9", 1, 9), ("10-19", 10, 19), ("20-39", 20, 39), ("40-59", 40, 59), ("60+", 60, 10**9)]
    vals = [sem[ref] for sem in por_tel.values() if ref in sem]
    dist = {"semana": ref, "rangos": [{"rango": r, "n": sum(1 for v in vals if a <= v <= b)} for r, a, b in rangos]}
    return {"semanas": out[-n:] if len(out) > n else out, "distribucion": dist}


# ---------- prioridad: a quién contactar primero ----------
def valores(con) -> dict:
    """Bono por nuevo y lo que deja cada viaje, tomados del último pago de DiDi con desglose."""
    bono, por_viaje = BONO_BASE, VIAJE_BASE
    f = con.execute("SELECT semana, desglose FROM pagos WHERE desglose IS NOT NULL ORDER BY semana DESC LIMIT 1").fetchone()
    if f:
        d = json.loads(f["desglose"])
        bono = d.get("bono_por_conductor") or bono
        fin = (date.fromisoformat(f["semana"]) + timedelta(days=7)).isoformat()
        v = con.execute("SELECT SUM(viajes) v FROM viajes_semana WHERE corte>? AND corte<=?", (f["semana"], fin)).fetchone()["v"]
        if v and d.get("por_ganancias"):
            por_viaje = d["por_ganancias"] / v
    return {"bono": round(bono), "por_viaje": round(por_viaje, 2)}


def prioridad(ahora: float | None = None, limite: int = 15) -> dict:
    ahora = ahora or time.time()
    iniciar()
    rec = recordatorios.lista(ahora)
    with db.conexion() as con:
        val = valores(con)
        semanas, por_tel, ult = _semanas(con)
        dias = _dias(ult) if ult else 7
        act = lunes_de(ult).isoformat() if ult else None
        fuera = {f["tel"] for f in con.execute("SELECT tel FROM no_recordar")}
        contactos = {f["tel"]: f["t"] for f in con.execute("SELECT tel, MAX(creado) t FROM contactos GROUP BY tel")}
        nts = defaultdict(list)
        for f in con.execute("SELECT tel, texto FROM notas ORDER BY id DESC"):
            if len(nts[f["tel"]]) < 2:
                nts[f["tel"]].append(f["texto"])
        lista = [dict(f) for f in con.execute("SELECT tel, nombre, grupo, detalle, viajes FROM dia_lista")]
        resp = motivos.ultimas(con)
    vistos = {x["tel"] for x in lista}
    lista += [{"tel": p["tel"], "nombre": p["nombre"], "grupo": "sin_empezar", "detalle": p["detalle"], "viajes": 0}
              for p in rec["grupos"]["sin_empezar"]["lista"] if p["tel"] not in vistos]
    bono, pv = val["bono"], val["por_viaje"]
    out = []
    for x in lista:
        if x["tel"] in fuera:
            continue
        sem = por_tel.get(x["tel"], {})
        previas = [v for s, v in sorted(sem.items()) if s != act][-4:]
        prom = sum(previas) / len(previas) if previas else 0
        g = x["grupo"]
        if g in PROB and g != "recuperar":
            valor = bono * PROB[g]
            razon = {"listo": f"Listo sin primer viaje: su primer viaje te deja ${bono:,} de bono",
                     "registro": f"Registro a la mitad ({x['detalle']})",
                     "rechazado": f"DiDi lo rechazó ({x['detalle']}); con una foto nueva se arregla",
                     "sin_empezar": "Mostró interés pero no ha empezado su registro"}[g]
        elif g == "sin_viajes":
            valor = max(prom, 5) * pv * 4  # lo que se pierde en un mes si no regresa
            razon = f"Hacía {round(prom)} viajes por semana y esta semana no ha manejado" if prom else "Sin viajes esta semana"
        elif g == "pocos":
            falta = max(prom * dias / 7 - (x["viajes"] or 0), 5)
            valor = falta * pv * 4
            razon = f"Lleva {x['viajes']} viajes, abajo de su ritmo ({round(prom)} por semana)" if prom else f"Lleva solo {x['viajes']} viajes esta semana"
        elif g == "recuperar":
            valor = 20 * pv * 4 * PROB["recuperar"]
            razon = "Conductor antiguo: DiDi te lo cuenta si regresa"
        else:
            continue
        ult_c = contactos.get(x["tel"])
        if ult_c and ahora - ult_c < 2 * DIA:
            valor *= 0.3
            razon += " · ya lo contactaste hace poco"
        r = resp.get(x["tel"])
        if r and ahora - r["creado"] < 30 * DIA:
            if r["interes"] == "no":
                continue
            if r["interes"] == "pendiente":
                valor *= 0.5
                razon += f" · dijo que lo va a pensar ({motivos.MOTIVOS.get(r['motivo'], r['motivo']).lower()})"
        out.append({"tel": x["tel"], "nombre": x["nombre"], "grupo": g, "detalle": x["detalle"],
                    "valor": round(valor), "razon": razon, "notas": nts.get(x["tel"], []),
                    "contactado": ult_c, "historial": previas})
    out.sort(key=lambda p: -p["valor"])
    return {"valores": val, "lista": out[:limite], "total": len(out), "liga": CFG.registro_url}


# ---------- con IA ----------
PROMPT_IA = """Eres analista de operaciones senior de Aliado Zona Este, franquicia de DiDi en Tijuana que registra y acompaña conductores.
El aliado gana un bono por cada conductor nuevo que hace su primer viaje y un porcentaje de lo que ganan sus conductores mientras siguen manejando. La meta es crecer ingresos con más control de la operación.

Te paso la meta del mes y su avance, las alertas de la semana y los candidatos a contactar hoy. Cada candidato trae un id, su grupo, el detalle, un valor estimado en pesos (lo que está en juego), sus viajes de semanas anteriores y notas del equipo.

Tarea:
1. "resumen": 2 o 3 frases claras para Jesús: cómo va el mes contra la meta y en qué enfocarse hoy.
2. "lista": los 10 a contactar primero, en orden, priorizando el dinero en juego y la probabilidad real de convertir (usa las notas: si dice "carro en taller", no es prioridad empujarlo a manejar hoy). Para cada uno: "id", "razon" (una frase) y "mensaje" (WhatsApp corto, cálido, en español de México, que empiece con "Hola {nombre} 👋 Soy Jesús de Zona Este, tu aliado de DiDi." y termine con una sola pregunta). No inventes promociones ni montos que no estén en los datos.

Responde SOLO con JSON: {"resumen": "...", "lista": [{"id": 0, "razon": "...", "mensaje": "..."}]}"""


def _contexto_ia(p: dict, av: dict, al: dict) -> str:
    cand = [{"id": i, "nombre": (c["nombre"] or "").split(" ")[0].title(), "grupo": c["grupo"], "detalle": c["detalle"],
             "valor": c["valor"], "viajes_semanas_previas": c["historial"], "notas": c["notas"],
             "contactado_hace_dias": round((time.time() - c["contactado"]) / DIA) if c["contactado"] else None}
            for i, c in enumerate(p["lista"])]
    res_al = {k: len(v) for k, v in al.items() if isinstance(v, list)}
    return json.dumps({"meta_del_mes": av, "alertas": res_al, "valores": p["valores"], "candidatos": cand}, ensure_ascii=False)


def _json(texto: str) -> dict:
    m = re.search(r"\{.*\}", texto, re.S)
    return json.loads(m.group(0)) if m else {}


def con_ia() -> dict:
    p = prioridad(limite=25)
    with db.conexion() as con:
        av, al = avance(con, metas(con)), alertas(con)
    base = {"resumen": "", "lista": p["lista"][:10], "ia": False, "liga": CFG.registro_url}
    if not p["lista"]:
        return {**base, "resumen": "No hay a quién contactar con los datos de hoy. Sube el reporte de DiDi."}
    if CFG.mock_llm or not CFG.anthropic_api_key:
        ind = {i["clave"]: i for i in av.get("indicadores", [])}
        v = ind.get("viajes")
        res = (f"Vas en {v['actual']:,} viajes del mes y al ritmo actual cerrarías en {v['proyeccion']:,} de {v['meta']:,}. "
               if v else "") + f"Empieza por los {min(10, len(p['lista']))} de esta lista: es donde más dinero hay en juego."
        return {**base, "resumen": res}
    try:
        from .agente import _cliente
        r = _cliente().messages.create(model=CFG.model, max_tokens=2500, system=PROMPT_IA,
                                       messages=[{"role": "user", "content": _contexto_ia(p, av, al)}])
        d = _json("".join(b.text for b in r.content if b.type == "text"))
        lista = []
        for it in d.get("lista", []):
            i = it.get("id")
            if isinstance(i, int) and 0 <= i < len(p["lista"]) and all(x["tel"] != p["lista"][i]["tel"] for x in lista):
                lista.append({**p["lista"][i], "razon": str(it.get("razon") or p["lista"][i]["razon"])[:300],
                              "mensaje": str(it.get("mensaje") or "")[:1000]})
        return {"resumen": str(d.get("resumen") or "")[:800], "lista": lista or base["lista"], "ia": bool(lista),
                "liga": CFG.registro_url}
    except Exception:
        log.exception("IA de prioridad")
        return {**base, "resumen": "La IA no respondió; esta es la lista ordenada por dinero en juego."}


# ---------- premios: la tabla y qué tan cerca va cada chofer ----------
def tabla_premios() -> list[dict]:
    from . import puntos as P
    H = herramientas
    filas = [{"etapa": "Nuevos", "cuando": f"primeros {H.BIENVENIDA_DIAS} días", "dinamica": "Bienvenida",
              "meta": f"{H.BIENVENIDA_VIAJES} viajes en sus primeros {H.BIENVENIDA_DIAS} días", "premio": P.REGALO}]
    filas += [{"etapa": "Todos", "cuando": "siempre", "dinamica": "Puntos",
               "meta": f"{n:,} puntos (1 viaje = 1 punto)", "premio": p} for n, p, _ in P.CATALOGO]
    filas += [{"etapa": "Todos", "cuando": "cada mes", "dinamica": "Constancia",
               "meta": f"Mínimo {P.CONSTANCIA_VIAJES} viajes en cada semana del mes", "premio": f"{P.CONSTANCIA_PUNTOS} puntos extra"},
              {"etapa": "Todos", "cuando": "cada mes", "dinamica": "Premio Mayor",
               "meta": f"El primero en llegar a {P.MAYOR_VIAJES} viajes",
               "premio": f"${P.MAYOR_ESCALA[-1][1]:,} a ${P.MAYOR_ESCALA[0][1]:,} en {P.MAYOR_SERVICIOS} (según los viajes del equipo)"},
              {"etapa": "Todos", "cuando": "cada año", "dinamica": "Premio del año · viajes",
               "meta": "El de más viajes del año", "premio": P.ANUAL["viajes"]},
              {"etapa": "Todos", "cuando": "cada año", "dinamica": "Premio del año · constancia",
               "meta": f"El que más semanas hizo mínimo {P.CONSTANCIA_VIAJES} viajes", "premio": P.ANUAL["semanas"]},
              {"etapa": "Todos", "cuando": "siempre", "dinamica": "Recomienda y gana",
               "meta": f"Su recomendado hace {H.RECOMENDADO_VIAJES} viajes en sus primeros {H.RECOMENDADO_DIAS} días", "premio": P.REFERIDO}]
    return filas


def avance_premio(tel: str) -> dict | None:
    """El siguiente premio de un chofer: cuánto lleva, cuánto le falta y para qué."""
    r = herramientas.consultar_mis_viajes(tel)
    if not r.get("encontrado"):
        return None
    etapa, bien, pts = r["etapa"].split(" (")[0], r.get("bienvenida"), r["puntos"]
    if bien and not bien["ganado"] and bien["dias_restantes"] > 0:
        x = {"dinamica": "Bienvenida", "lleva": bien["viajes"], "meta": bien["meta"], "premio": "lavado completo de regalo",
             "dias": bien["dias_restantes"]}
    elif pts["siguiente"]:
        s = pts["siguiente"]
        x = {"dinamica": "Puntos", "lleva": pts["saldo"], "meta": s["puntos"], "premio": s["premio"].lower()}
    else:
        x = {"dinamica": "Premio Mayor", "lleva": r["viajes_mes"], "meta": r["premio_mayor"]["meta"],
             "premio": f"${r['premio_mayor']['premio_hoy']:,} en servicio para su auto"}
    x.update(etapa=etapa, faltan=max(0, x["meta"] - x["lleva"]), pct=round(min(1, x["lleva"] / x["meta"]), 3) if x["meta"] else 0,
             nombre=r["nombre"])
    return x


def premios() -> dict:
    iniciar()
    with db.conexion() as con:
        cond = [dict(f) for f in con.execute("SELECT tel, nombre FROM conductores ORDER BY nombre")]
        fuera = {f["tel"] for f in con.execute("SELECT tel FROM no_recordar")}
    choferes = []
    for c in cond:
        a = avance_premio(c["tel"])
        if a and (a["lleva"] > 0 or a["dinamica"] == "Bienvenida"):
            choferes.append({**a, "tel": c["tel"], "nombre": c["nombre"], "no_recordar": c["tel"] in fuera})
    choferes.sort(key=lambda x: (-x["pct"], x["faltan"]))
    return {"tabla": tabla_premios(), "choferes": choferes, "plantilla_zoe": bool(plantillas.activa("avance")),
            "reglas": "Desde el 31 de diciembre de 2026. 1 viaje completado = 1 punto (reporte oficial de DiDi). Los puntos no caducan "
                      "mientras el conductor siga activo; se pierden con 60 días sin viajes. Los premios se pueden ceder o vender "
                      "si el conductor así lo decide. Todo se gana por mérito, nunca por sorteo."}


# ---------- ficha del chofer ----------
def ficha(tel: str) -> dict:
    iniciar()
    with db.conexion() as con:
        c = con.execute("SELECT * FROM conductores WHERE tel=?", (tel,)).fetchone()
        i = con.execute("SELECT nombre, zona, tiene_auto, etapa, estatus_didi, creado FROM interesados WHERE tel=?", (tel,)).fetchone()
        d = con.execute("SELECT nombre, grupo, detalle, promo FROM dia_lista WHERE tel=?", (tel,)).fetchone()
        semanas = [{"semana": lunes_de(f["corte"]).isoformat(), "viajes": f["viajes"], "horas": f["horas"]}
                   for f in con.execute("SELECT corte, viajes, horas FROM viajes_semana WHERE tel=? ORDER BY corte", (tel,))]
        cont = [f["creado"] for f in con.execute("SELECT creado FROM contactos WHERE tel=? ORDER BY creado DESC LIMIT 10", (tel,))]
        msgs = [dict(f) for f in con.execute("SELECT rol, contenido, ts FROM mensajes WHERE tel=? ORDER BY id DESC LIMIT 6", (tel,))]
        fuera = con.execute("SELECT 1 FROM no_recordar WHERE tel=?", (tel,)).fetchone() is not None
    if not (c or i or d):
        raise HTTPException(404, "No encontramos ese celular")
    alta = c["alta"] if c else None
    et = herramientas.etapa(alta) if alta else None
    return {"tel": tel, "nombre": (c and c["nombre"]) or (i and i["nombre"]) or (d and d["nombre"]) or "",
            "estatus": (c and c["estatus"]) or (i and (i["estatus_didi"] or i["etapa"])) or "",
            "origen": c and c["origen"], "alta": alta, "ultimo_viaje": c and c["ultimo_viaje"],
            "etapa": {"e1": "Etapa 1 (meses 1 a 3)", "e2": "Etapa 2 (meses 4 y 5)", "e3": "Etapa 3 (mes 6 en adelante)"}.get(et),
            "zona": i and i["zona"], "tiene_auto": i and i["tiene_auto"],
            "grupo": d and d["grupo"], "detalle": d and d["detalle"], "promo": d and d["promo"],
            "semanas": semanas[-12:], "notas": notas_de(tel), "contactos": cont, "mensajes": list(reversed(msgs)),
            "con_jesus": db.en_pausa(tel), "no_recordar": fuera,
            "respuestas": motivos.de(tel), "validaciones": validacion.de(tel), "placa": validacion.placa_de(tel), "premio": avance_premio(tel) if c else None}


# ---------- rutas ----------
@router.get("/admin/control")
def ver(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        m = metas(con)
        return {"metas": m, "avance": avance(con, m), "alertas": alertas(con), "historial": historial(con),
                "comparativo": comparativo(con)}


class Metas(BaseModel):
    primeros: int = Field(ge=0, le=100000)
    activos: int = Field(ge=0, le=100000)
    viajes: int = Field(ge=0, le=10000000)


@router.post("/admin/control/metas")
def guardar_metas(m: Metas, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        con.execute("INSERT OR REPLACE INTO ajustes(clave, valor) VALUES ('metas', ?)", (json.dumps(m.model_dump()),))
    return ver(x_admin_key)


@router.get("/admin/control/prioridad")
def ver_prioridad(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return prioridad()


@router.post("/admin/control/ia")
def ver_ia(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return con_ia()


@router.get("/admin/premios")
def ver_premios(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return premios()


@router.get("/admin/conductor/{tel}")
def ver_ficha(tel: str, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return ficha(_tel(tel))


class Nota(BaseModel):
    texto: str = Field(min_length=1, max_length=500)


@router.post("/admin/conductor/{tel}/nota")
def nueva_nota(tel: str, n: Nota, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    if not n.texto.strip():
        raise HTTPException(400, "Escribe la nota")
    return agregar_nota(_tel(tel), n.texto)


@router.delete("/admin/conductor/nota/{nid}")
def borrar_nota(nid: int, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM notas WHERE id=?", (nid,))
    return {"ok": True}
