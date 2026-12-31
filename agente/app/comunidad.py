"""Comunidad: mensajes con las métricas del grupo de choferes.

- Los mensajes del grupo comparan el día, la semana o el mes contra el periodo anterior y terminan con
  una pregunta para abrir la charla. Solo totales y nombre + inicial; nunca teléfonos.
"""
import random
from collections import defaultdict

from fastapi import APIRouter, Header, HTTPException

from . import db
from .cuentas import mes_de_semana, nombre_mes
from .equipo import _admin, nombre_corto

router = APIRouter()

PREGUNTAS_CHARLA = [
    "¿A qué hora les ha ido mejor esta semana? 🕐",
    "¿Qué colonia de la Zona Este les deja más viajes cortos? 📍",
    "¿Cuál es su truco para completar el reto más rápido? 🏁",
    "¿Dónde cargan gasolina más barata por la Zona Este? ⛽",
    "¿Qué les gustaría que mejoremos en Zona Este? 🧡",
    "¿Cuántas horas manejaron hoy y cuántos viajes sacaron? 🚗",
]


def iniciar():
    """Ya no hay tablas propias: la encuesta se quitó."""


# ---------- métricas para el grupo de choferes ----------
def _pct(a: float, b: float) -> str:
    if not b:
        return ""
    d = round((a - b) * 100 / b)
    return " (igual que el anterior)" if d == 0 else f" ({'+' if d > 0 else ''}{d}% vs. anterior)"


def _num(n: float) -> str:
    return f"{round(n):,}"


def _periodos(con, periodo: str):
    """[(clave, {tel: viajes})] del periodo pedido, de más viejo a más nuevo."""
    tot: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for f in con.execute("SELECT tel, corte, viajes FROM viajes_semana"):
        clave = mes_de_semana(f["corte"]) if periodo == "mes" else f["corte"]
        tot[clave][f["tel"]] += f["viajes"] or 0
    return sorted(tot.items())


def _existe(con, tabla: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabla,)).fetchone() is not None


def metricas(con, periodo: str) -> dict:
    ocultos = {f["tel"] for f in con.execute("SELECT tel FROM podio_ocultos")} if _existe(con, "podio_ocultos") else set()
    nombres = {f["tel"]: f["nombre"] for f in con.execute("SELECT tel, nombre FROM conductores")}
    if periodo == "dia":
        if not _existe(con, "dia_meta"):
            return {"periodo": "dia", "hay_datos": False}
        meta = {f["clave"]: f["valor"] for f in con.execute("SELECT clave, valor FROM dia_meta")}
        if not meta.get("corte"):
            return {"periodo": "dia", "hay_datos": False}
        v, a, n = int(float(meta.get("viajes") or 0)), int(meta.get("con_viajes") or 0), int(meta.get("conductores") or 0)
        top = [dict(f) for f in con.execute("SELECT tel, nombre, viajes FROM dia_lista WHERE viajes>0 ORDER BY viajes DESC")]
        top = [x for x in top if x["tel"] not in ocultos][:3]
        L = [f"📊 *Así vamos · reporte del {meta['corte'][:10]}*", "",
             f"🚗 Viajes del grupo: {_num(v)}",
             f"👥 Choferes con viajes: {a} de {n}",
             f"📈 Promedio por chofer activo: {_num(v / a if a else 0)} viajes"]
        if top:
            L += ["", "🏆 *Van arriba:*"] + [f"{['🥇', '🥈', '🥉'][i]} {nombre_corto(x['nombre'])}: {x['viajes']} viajes"
                                            for i, x in enumerate(top)]
        return {"periodo": "dia", "hay_datos": True, "clave": meta["corte"], "lineas": L, "viajes": v, "activos": a,
                "top": [{"nombre": nombre_corto(x["nombre"]), "viajes": x["viajes"]} for x in top]}
    serie = _periodos(con, periodo)
    if not serie:
        return {"periodo": periodo, "hay_datos": False}
    clave, act = serie[-1]
    ant = serie[-2][1] if len(serie) > 1 else {}
    if periodo == "mes" and len(serie) > 1:  # el mes en curso va a medias: compara contra las mismas semanas del anterior
        cortes = sorted({f["corte"] for f in con.execute("SELECT corte FROM viajes_semana")})
        n = sum(1 for c in cortes if mes_de_semana(c) == clave)
        previas = [c for c in cortes if mes_de_semana(c) == serie[-2][0]][:n]
        ant = defaultdict(int)
        for f in con.execute(f"SELECT tel, viajes FROM viajes_semana WHERE corte IN ({','.join('?' * len(previas))})", previas):
            ant[f["tel"]] += f["viajes"] or 0
    v, va = sum(act.values()), sum(ant.values())
    a, aa = sum(1 for x in act.values() if x > 0), sum(1 for x in ant.values() if x > 0)
    prom, proma = (v / a if a else 0), (va / aa if aa else 0)
    top = [(t, n) for t, n in sorted(act.items(), key=lambda x: -x[1]) if n > 0 and t in nombres and t not in ocultos][:3]
    subieron = sum(1 for t, n in act.items() if n > ant.get(t, 0) and ant.get(t, 0) > 0)
    titulo = f"en lo que va de {nombre_mes(clave)}" if periodo == "mes" else f"en la semana (corte {clave[:10]})"
    L = [f"📊 *Así nos fue {titulo}*", "",
         f"🚗 Viajes del grupo: {_num(v)}{_pct(v, va)}",
         f"👥 Choferes con viajes: {a}{_pct(a, aa)}",
         f"📈 Promedio por chofer: {_num(prom)} viajes{_pct(prom, proma)}"]
    if ant:
        L.append(f"💪 {subieron} chofer{'es' if subieron != 1 else ''} subieron sus viajes contra el periodo anterior")
    if top:
        L += ["", "🏆 *Los que más movieron:*"] + [f"{['🥇', '🥈', '🥉'][i]} {nombre_corto(nombres[t])}: {n} viajes"
                                                    for i, (t, n) in enumerate(top)]
    return {"periodo": periodo, "hay_datos": True, "clave": clave, "lineas": L,
            "viajes": v, "viajes_ant": va, "activos": a, "activos_ant": aa, "promedio": round(prom, 1),
            "promedio_ant": round(proma, 1), "subieron": subieron,
            "top": [{"nombre": nombre_corto(nombres[t]), "viajes": n} for t, n in top]}


@router.get("/admin/grupo/metricas")
def mensaje_grupo(periodo: str = "semana", x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    if periodo not in ("dia", "semana", "mes"):
        raise HTTPException(400, "periodo: dia, semana o mes")
    with db.conexion() as con:
        m = metricas(con, periodo)
    if m["hay_datos"]:
        pregunta = random.choice(PREGUNTAS_CHARLA)
        m["texto"] = "\n".join(m["lineas"] + ["", f"💬 {pregunta}", "Cuéntennos aquí 👇"])
    m["preguntas_charla"] = PREGUNTAS_CHARLA
    return m
