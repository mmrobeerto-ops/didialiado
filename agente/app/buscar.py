"""Buscar a una persona por nombre (o parte del nombre, sin importar acentos ni mayúsculas) o por celular.

Busca en todo lo que hay: interesados (Gaxi, página, reporte de DiDi), conductores y la lista del último reporte.
Jesús lo usa en el panel y también por WhatsApp: si le escribe a Gaxi desde su número «busca Chacón», ella le contesta.
"""
import re
import time
import unicodedata

from fastapi import APIRouter, Header

from . import db
from .config import CFG
from .equipo import _admin

router = APIRouter()

GRUPO_TXT = {"listo": "Listo para conducir, sin primer viaje", "registro": "En proceso de registro", "rechazado": "Documento rechazado",
             "sin_viajes": "Conductor sin viajes esta semana", "pocos": "Conductor con pocos viajes", "bien": "Conductor activo",
             "recuperar": "Exconductor para recuperar", "sin_empezar": "No ha empezado su registro"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def _personas() -> dict[str, dict]:
    out: dict[str, dict] = {}

    def p(tel):
        return out.setdefault(tel, {"tel": tel, "nombre": "", "estatus": "", "detalle": "", "grupo": "", "ultimo_viaje": None,
                                    "zona": "", "fuente": []})
    with db.conexion() as con:
        def filas(sql):
            try:
                return con.execute(sql).fetchall()
            except Exception:
                return []
        for f in filas("SELECT tel, nombre, estatus, ultimo_viaje FROM conductores"):
            x = p(f["tel"])
            x.update({"nombre": f["nombre"] or x["nombre"], "estatus": f["estatus"] or "", "ultimo_viaje": f["ultimo_viaje"]})
            x["fuente"].append("conductor")
        for f in filas("SELECT tel, nombre, etapa, estatus_didi, zona, origen FROM interesados"):
            x = p(f["tel"])
            x["nombre"] = x["nombre"] or f["nombre"] or ""
            x["estatus"] = x["estatus"] or f["estatus_didi"] or f["etapa"] or ""
            x["zona"] = f["zona"] or ""
            x["fuente"].append(f["origen"] or "interesado")
        for f in filas("SELECT tel, nombre, grupo, detalle FROM dia_lista"):
            x = p(f["tel"])
            x["nombre"] = x["nombre"] or f["nombre"] or ""
            x.update({"grupo": f["grupo"], "detalle": f["detalle"] or ""})
    return out


def buscar(q: str, limite: int = 20) -> dict:
    q = (q or "").strip()
    dig = re.sub(r"\D", "", q)
    personas = _personas()
    res = []
    if len(dig) >= 4 and len(dig) >= len(re.sub(r"\s", "", q)) - 2:  # busca por celular (o parte)
        res = [(2, x) for x in personas.values() if dig[-10:] in x["tel"]]
    else:
        toks = [t for t in norm(q).split() if len(t) >= 2]
        if not toks:
            return {"q": q, "total": 0, "resultados": []}
        for x in personas.values():
            palabras = norm(x["nombre"]).split()
            n = sum(1 for t in toks if any(w.startswith(t) or (len(t) >= 4 and t in w) for w in palabras))
            if n == len(toks):
                res.append((2, x))
            elif n and len(toks) > 1:
                res.append((1, x))  # coincide en parte: por si escribió mal un apellido
        if any(s == 2 for s, _ in res):
            res = [r for r in res if r[0] == 2]
    res.sort(key=lambda r: (-r[0], r[1]["nombre"]))
    out = []
    for s, x in res[:limite]:
        out.append({**x, "exacto": s == 2, "grupo_txt": GRUPO_TXT.get(x["grupo"], ""), "fuente": sorted(set(x["fuente"]))})
    return {"q": q, "total": len(res), "resultados": out}


# ---------- Jesús le pregunta a Gaxi por WhatsApp ----------
PEDIDO = re.compile(r"^\s*[¿?]?\s*(?:busca(?:r|me)?|b[uú]scame|quien es|qui[eé]n es|info(?:rmaci[oó]n)?(?: de)?|datos de|"
                    r"(?:ahi|ah[ií]|hay)\s+alg[uú]n[oa]?|tienes a|est[aá])\s+(?:a\s+|al\s+|el\s+|la\s+)?(.+?)"
                    r"(?:\s+(?:en|para)\s+(?:los|el|la)\s+\w+.*)?\s*[?.!]*$", re.I)


def es_jesus(tel: str) -> bool:
    a = re.sub(r"\D", "", CFG.asesor_tel or "")[-10:]
    return bool(a) and re.sub(r"\D", "", tel or "")[-10:] == a


def pedido(texto: str) -> str | None:
    m = PEDIDO.match(texto or "")
    return m.group(1).strip(" ?¿.") if m else None


def _hace(ts: float) -> str:
    d = int((time.time() - ts) // 86400)
    return "hoy" if d <= 0 else "ayer" if d == 1 else f"hace {d} días"


def texto_para_jesus(q: str) -> str:
    r = buscar(q, 8)
    if not r["resultados"]:
        return (f"🔎 No encontré a «{q}» en el panel.\n\nPuede que todavía no esté en el reporte de DiDi ni le haya escrito a Gaxi."
                " Prueba con un solo apellido o con su celular (ej. «busca 6641234567»).")
    L = [f"🔎 «{q}»: {r['total']} resultado{'s' if r['total'] != 1 else ''}" + ("" if r["resultados"][0]["exacto"] else " parecido(s)")]
    for i, x in enumerate(r["resultados"], 1):
        est = x["grupo_txt"] or x["estatus"] or "Sin estatus"
        L.append(f"\n{i}. *{x['nombre'] or 'Sin nombre'}* · {x['tel']}\n   {est}" + (f" · {x['detalle']}" if x["detalle"] else ""))
        if x["ultimo_viaje"]:
            L.append(f"   Último viaje: {x['ultimo_viaje'][:10]}")
    if len(r["resultados"]) == 1:
        tel = r["resultados"][0]["tel"]
        with db.conexion() as con:
            def uno(sql):
                try:
                    return con.execute(sql, (tel,)).fetchone()
                except Exception:
                    return None
            n = uno("SELECT texto, creado FROM notas WHERE tel=? ORDER BY id DESC LIMIT 1")
            c = uno("SELECT MAX(creado) t FROM contactos WHERE tel=?")
            rs = uno("SELECT motivo, interes, texto FROM respuestas WHERE tel=? ORDER BY id DESC LIMIT 1")
            v = uno("SELECT resultado, tipo FROM validaciones WHERE tel=? ORDER BY id DESC LIMIT 1")
            m = uno("SELECT contenido, ts FROM mensajes WHERE tel=? AND rol='user' ORDER BY id DESC LIMIT 1")
        if c and c["t"]:
            L.append(f"   Le escribiste: {_hace(c['t'])}")
        if n:
            L.append(f"   Nota: {n['texto']}")
        if rs:
            L.append(f"   Respuesta: {rs['texto'] or rs['motivo']} ({rs['interes']})")
        if v:
            L.append(f"   Chatbot DiDi: {'lead potencial' if v['resultado'] == 'potencial' else 'sin potencial'} ({v['tipo']})")
        if m:
            L.append(f"   Último mensaje a Gaxi ({_hace(m['ts'])}): «{(m['contenido'] or '')[:120]}»")
    else:
        L.append("\nPara ver más de uno, búscalo por su celular.")
    return "\n".join(L)


@router.get("/admin/buscar")
def ver(q: str = "", x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return buscar(q)
