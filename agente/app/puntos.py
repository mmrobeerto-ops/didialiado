"""Premios 2027: puntos canjeables, constancia, premio mayor del mes y premios del año.

Se pagan con el 20 % de lo que DiDi le paga al aliado. En diciembre de 2026 DiDi pagó unos $4 por viaje del equipo,
así que el fondo de premios es de unos $0.80 por viaje. Para que se sostenga:
  - 4 puntos ≈ $1 de premio (cada viaje regresa unos $0.25 en puntos, alrededor de un tercio del fondo).
  - El Premio Mayor es de $3,000 fijos; mientras el fondo no alcance, la diferencia la ponen Jesús y el dueño.

- Puntos: 1 viaje = 1 punto (reporte oficial de DiDi, desde la semana del 31 de diciembre de 2026).
  Se canjean por servicios para el auto del catálogo. No caducan mientras el conductor siga activo: se pierden
  si pasa 60 días sin viajes. Jesús registra cada canje en el panel y se descuenta del saldo.
- Constancia: 100 puntos extra al cerrar el mes si hizo mínimo 15 viajes en cada semana de ese mes.
- Premio mayor: el primero en llegar a 750 viajes en el mes gana $3,000 fijos. Mientras el fondo no alcance,
  la diferencia la ponen Jesús y el dueño.
- Premios finales del año: vuelo redondo para 2 al de más viajes y pase doble a un partido de la Liga MX al que
  más semanas hizo mínimo 15 viajes (solo vuelos / solo entradas, en 2028, avisando con un mes). Solo si el equipo cierra el año con 100 activos (1+ viaje en diciembre).
- Cualquier premio se puede ceder o vender a otra persona si el conductor así lo decide.
"""
import time
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import db
from .cuentas import lunes_de, mes_de_semana, nombre_mes
from .equipo import _admin

router = APIRouter()

INICIO_PUNTOS = "2027-01"  # primer mes del Premio Mayor, la constancia y los premios del año
INICIO_SEMANA = date(2026, 12, 28)  # los viajes suman puntos desde la semana del 31 de diciembre de 2026
VENCEN_DIAS = 60
PUNTOS_POR_PESO = 4
CATALOGO = [  # (puntos, premio, lo que nos cuesta aproximadamente en pesos)
    (600, "Lavado de auto", 150),
    (800, "Bono de gasolina de $200", 200),
    (1000, "Recarga de gas del aire acondicionado (tanque chico)", 240),
    (1200, "Cambio de aceite: mano de obra y filtro (tú traes el aceite)", 300),
    (1300, "Cambio de filtro de aire con instalación", 330),
    (1400, "Recarga de gas del aire acondicionado (tanque grande)", 350),
    (2000, "Bono de gasolina de $500", 500),
]
EMPIEZA = "el 31 de diciembre de 2026"
CONSTANCIA_VIAJES, CONSTANCIA_PUNTOS = 15, 100
MAYOR_VIAJES = 750
# (viajes del equipo en el mes, premio en pesos). Premio fijo de $3,000.
MAYOR_ESCALA = [(0, 3000)]
MAYOR_SERVICIOS = "servicios para su auto o bonos de gasolina"
ANUAL = {"viajes": "Vuelo redondo para 2 personas en 2028, a donde quiera dentro de México (solo los vuelos)",
         "semanas": "Pase doble a cualquier partido de la Liga MX en 2028 (solo las entradas)"}
ANUAL_AVISO = "un mes antes nos avisa el destino y las fechas del vuelo, o el partido que quiere"
ANUAL_META_ACTIVOS = 100  # los premios finales se entregan si el equipo cierra el año con 100 activos
ANUAL_CONDICION = ("solo si cerramos 2027 con 100 conductores activos (con al menos 1 viaje en diciembre de 2027 "
                   "según el reporte oficial de DiDi)")
REGALO = "Lavado de auto de regalo"  # Bienvenida
REFERIDO = "Bono de gasolina de $300"  # Recomienda y gana
VENDER = "Los premios se pueden ceder o vender a otra persona si el conductor así lo decide."

ESQUEMA = """
CREATE TABLE IF NOT EXISTS canjes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, tel TEXT NOT NULL, premio TEXT NOT NULL, puntos INTEGER NOT NULL,
  nota TEXT, creado REAL);
"""


def iniciar():
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def monto_mayor(viajes_equipo_mes: int) -> int:
    return next(m for minimo, m in MAYOR_ESCALA if viajes_equipo_mes >= minimo)


def _cortes_por_mes(con) -> dict[str, set]:
    """Semanas del reporte en cada mes (de todo el equipo): sirven para saber si alguien faltó una semana."""
    out: dict[str, set] = defaultdict(set)
    for f in con.execute("SELECT DISTINCT corte FROM viajes_semana"):
        out[mes_de_semana(f["corte"])].add(lunes_de(f["corte"]))
    return out


def estado(con, tel: str, hoy: date | None = None) -> dict:
    """Saldo de puntos de un conductor, de dónde salen y qué premio le sigue."""
    iniciar()
    hoy = hoy or date.today()
    semanas: dict[date, int] = defaultdict(int)
    for f in con.execute("SELECT corte, viajes FROM viajes_semana WHERE tel=?", (tel,)):
        if lunes_de(f["corte"]) >= INICIO_SEMANA:
            semanas[lunes_de(f["corte"])] += f["viajes"] or 0
    con_viajes = sorted(s for s, v in semanas.items() if v > 0)
    # Los puntos se pierden si pasan 60 días sin viajes: solo cuenta desde la última vez que regresó
    desde = con_viajes[0] if con_viajes else None
    for a, b in zip(con_viajes, con_viajes[1:]):
        if (b - a).days > VENCEN_DIAS:
            desde = b
    vencidos = bool(con_viajes) and (hoy - con_viajes[-1]).days > VENCEN_DIAS + 7  # 7 días de atraso del reporte
    viajes = sum(v for s, v in semanas.items() if desde and s >= desde)
    cortes = _cortes_por_mes(con)
    ult = max((s for m in cortes.values() for s in m), default=None)
    mes_actual = mes_de_semana(ult.isoformat()) if ult else hoy.strftime("%Y-%m")
    constancia = [m for m in sorted(cortes) if INICIO_PUNTOS <= m < mes_actual and desde
                  and max(cortes[m]) >= desde and all(semanas.get(s, 0) >= CONSTANCIA_VIAJES for s in cortes[m])]
    inicio_ts = time.mktime(desde.timetuple()) if desde else 0
    canjes = [dict(f) for f in con.execute("SELECT id, premio, puntos, creado FROM canjes WHERE tel=? ORDER BY creado", (tel,))]
    canjeados = sum(c["puntos"] for c in canjes if c["creado"] >= inicio_ts)
    ganados = viajes + CONSTANCIA_PUNTOS * len(constancia)
    saldo = 0 if vencidos else max(0, ganados - canjeados)
    siguiente = next(({"premio": p, "puntos": n, "faltan": n - saldo} for n, p, _ in CATALOGO if n > saldo), None)
    # Constancia del mes en curso: cuántas semanas lleva con 15 viajes o más
    sem_mes = sorted(cortes.get(mes_actual, set()))
    return {"saldo": saldo, "viajes_que_suman": viajes, "puntos_constancia": CONSTANCIA_PUNTOS * len(constancia),
            "meses_constancia": constancia, "canjeados": canjeados, "vencidos": vencidos,
            "alcanza_para": [p for n, p, _ in CATALOGO if n <= saldo], "siguiente": siguiente,
            "constancia_mes": {"mes": mes_actual, "semanas": len(sem_mes),
                               "cumplidas": sum(1 for s in sem_mes if semanas.get(s, 0) >= CONSTANCIA_VIAJES),
                               "va_bien": all(semanas.get(s, 0) >= CONSTANCIA_VIAJES for s in sem_mes)},
            "empieza": EMPIEZA, "canjes": canjes[-10:]}


def carrera_mayor(con, mes: str) -> dict:
    """Quién llegó primero a 750 viajes en el mes (por semana del reporte; empate: más viajes esa semana)."""
    acum: dict[str, list] = defaultdict(list)
    total = 0
    for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana ORDER BY corte"):
        if mes_de_semana(f["corte"]) == mes:
            acum[f["tel"]].append((f["corte"], f["viajes"] or 0))
            total += f["viajes"] or 0
    llegada = {}
    for tel, filas in acum.items():
        s = 0
        for corte, v in filas:
            s += v
            if s >= MAYOR_VIAJES:
                llegada[tel] = (corte, -s)
                break
    orden = sorted(llegada, key=lambda t: llegada[t])
    return {"mes": mes, "viajes_equipo": total, "monto": monto_mayor(total), "primero": orden[0] if orden else None,
            "llegaron": {t: llegada[t][0] for t in orden}}


def anual(con, anio: str) -> dict:
    """Premios del año: más viajes y más semanas activas (empate: más viajes)."""
    viajes, semanas, por_mes = defaultdict(int), defaultdict(set), defaultdict(set)
    for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana"):
        if mes_de_semana(f["corte"])[:4] == anio and (f["viajes"] or 0) > 0:
            viajes[f["tel"]] += f["viajes"]
            por_mes[mes_de_semana(f["corte"])].add(f["tel"])
            if f["viajes"] >= CONSTANCIA_VIAJES:  # semana que cuenta: conectado y mínimo 15 viajes
                semanas[f["tel"]].add(lunes_de(f["corte"]))
    nombres = {f["tel"]: f["nombre"] for f in con.execute("SELECT tel, nombre FROM conductores")}
    fila = lambda t: {"tel": t, "nombre": nombres.get(t, t), "viajes": viajes[t], "semanas": len(semanas[t])}
    ult = max(por_mes) if por_mes else None
    return {"anio": anio, "premios": ANUAL, "condicion": ANUAL_CONDICION, "meta_activos": ANUAL_META_ACTIVOS,
            "activos_mes": ult, "activos": len(por_mes[ult]) if ult else 0,
            "por_viajes": [fila(t) for t in sorted(viajes, key=lambda t: -viajes[t])][:10],
            "por_semanas": [fila(t) for t in sorted(viajes, key=lambda t: (-len(semanas[t]), -viajes[t]))][:10]}


def lugar_anual(con, tel: str, anio: str) -> dict | None:
    a = anual(con, anio)
    pv = next((i + 1 for i, f in enumerate(a["por_viajes"]) if f["tel"] == tel), None)
    ps = next((i + 1 for i, f in enumerate(a["por_semanas"]) if f["tel"] == tel), None)
    return {"anio": anio, "lugar_por_viajes": pv, "lugar_por_semanas": ps} if (pv or ps) else None


# ---------- panel ----------
@router.get("/admin/puntos")
def ver(x_admin_key: str | None = Header(default=None)):
    """Saldo de puntos de cada conductor del reporte y el catálogo."""
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        cond = con.execute("SELECT tel, nombre FROM conductores ORDER BY nombre").fetchall()
        filas = []
        for c in cond:
            e = estado(con, c["tel"])
            if e["saldo"] or e["canjeados"] or e["viajes_que_suman"]:
                filas.append({"tel": c["tel"], "nombre": c["nombre"], **{k: e[k] for k in
                              ("saldo", "viajes_que_suman", "puntos_constancia", "canjeados", "vencidos", "alcanza_para", "siguiente")}})
        canjes = [dict(f) for f in con.execute(
            "SELECT k.*, c.nombre FROM canjes k LEFT JOIN conductores c ON c.tel=k.tel ORDER BY k.creado DESC LIMIT 50")]
        hoy = date.today()
        anio = mes_de_semana(hoy.isoformat())[:4]
        a = anual(con, max(anio, INICIO_PUNTOS[:4]))
    filas.sort(key=lambda f: -f["saldo"])
    return {"filas": filas, "canjes": canjes, "anual": a, "empieza": EMPIEZA,
            "catalogo": [{"puntos": n, "premio": p, "costo": c} for n, p, c in CATALOGO],
            "reglas": {"puntos_por_peso": PUNTOS_POR_PESO, "vencen_dias": VENCEN_DIAS, "constancia_viajes": CONSTANCIA_VIAJES,
                       "constancia_puntos": CONSTANCIA_PUNTOS, "mayor_viajes": MAYOR_VIAJES,
                       "mayor_escala": [{"desde": d, "monto": m} for d, m in reversed(MAYOR_ESCALA)], "vender": VENDER}}


class Canje(BaseModel):
    tel: str = Field(min_length=10, max_length=16)
    premio: str = Field(min_length=2, max_length=120)
    nota: str = Field(default="", max_length=300)


@router.post("/admin/puntos/canje")
def canjear(c: Canje, x_admin_key: str | None = Header(default=None)):
    """Registra que el conductor cambió sus puntos por un premio del catálogo (se descuentan del saldo)."""
    _admin(x_admin_key)
    item = next(((n, p) for n, p, _ in CATALOGO if p == c.premio), None)
    if not item:
        raise HTTPException(400, "Ese premio no está en el catálogo")
    with db.conexion() as con:
        iniciar()
        e = estado(con, c.tel)
        if e["saldo"] < item[0]:
            raise HTTPException(400, f"Le faltan {item[0] - e['saldo']:,} puntos para {item[1]}")
        con.execute("INSERT INTO canjes(tel, premio, puntos, nota, creado) VALUES (?,?,?,?,?)",
                    (c.tel, item[1], item[0], c.nota.strip() or None, time.time()))
    return ver(x_admin_key)


@router.delete("/admin/puntos/canje/{cid}")
def deshacer(cid: int, x_admin_key: str | None = Header(default=None)):
    """Borra un canje registrado por error (los puntos regresan al saldo)."""
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM canjes WHERE id=?", (cid,))
    return ver(x_admin_key)
