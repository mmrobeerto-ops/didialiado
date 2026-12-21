"""Respuestas y motivos: qué dicen los choferes cuando se les contacta y por qué dejan de manejar o de registrarse.

Llegan por dos caminos:
- Gaxi, cuando alguien le dice por WhatsApp que ya no quiere seguir (o contesta NO al último recordatorio).
- Jesús, desde el panel, cuando anota lo que le respondieron en una llamada, por WhatsApp o en persona.

Cada respuesta guarda el motivo (de una lista fija para poder contarlos), si la persona sigue interesada y
el texto tal cual. El estado de cada persona es su respuesta más reciente.
"""
import time
from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import db, recordatorios
from .equipo import _admin

router = APIRouter()
DIA = 86400

ESQUEMA = """
CREATE TABLE IF NOT EXISTS respuestas (id INTEGER PRIMARY KEY AUTOINCREMENT, tel TEXT NOT NULL, motivo TEXT NOT NULL,
  interes TEXT NOT NULL, texto TEXT, fuente TEXT NOT NULL, creado REAL);
CREATE INDEX IF NOT EXISTS ix_respuestas_tel ON respuestas(tel, id);
"""

MOTIVOS = {
    "otro_trabajo": "Consiguió otro trabajo o no tiene tiempo",
    "ganancia": "No le conviene lo que gana",
    "otra_app": "Se fue a otra app",
    "sin_auto": "Sin auto o auto en taller",
    "documentos": "Documentos o rechazo de DiDi",
    "seguridad": "Inseguridad",
    "personal": "Salud o asunto personal",
    "fuera": "Se mudó o está fuera de la ciudad",
    "no_contesta": "No contesta",
    "sin_motivo": "No le interesa, no dijo por qué",
    "otro": "Otro",
}
INTERES = {
    "sigue": "Sigue o va a volver",
    "pendiente": "Lo va a pensar",
    "no": "Ya no le interesa",
}
FUENTES = {"zoe": "Gaxi (WhatsApp)", "llamada": "Llamada de Jesús", "whatsapp": "WhatsApp de Jesús",
           "persona": "En persona"}


def iniciar():
    recordatorios.iniciar()
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def registrar(tel: str, motivo: str, interes: str, texto: str = "", fuente: str = "zoe") -> dict:
    """Guarda una respuesta. Si ya no le interesa, deja de recibir recordatorios."""
    iniciar()
    motivo = motivo if motivo in MOTIVOS else "otro"
    interes = interes if interes in INTERES else "pendiente"
    fuente = fuente if fuente in FUENTES else "zoe"
    with db.conexion() as con:
        cur = con.execute("INSERT INTO respuestas(tel, motivo, interes, texto, fuente, creado) VALUES (?,?,?,?,?,?)",
                          (tel, motivo, interes, (texto or "").strip()[:500], fuente, time.time()))
        rid = cur.lastrowid
    if interes == "no":
        recordatorios.no_recordar(tel)
    return {"ok": True, "id": rid}


def de(tel: str, limite: int = 10) -> list[dict]:
    iniciar()
    with db.conexion() as con:
        filas = con.execute("SELECT id, motivo, interes, texto, fuente, creado FROM respuestas WHERE tel=? ORDER BY id DESC LIMIT ?",
                            (tel, limite)).fetchall()
    return [_bonita(dict(f)) for f in filas]


def ultimas(con) -> dict[str, dict]:
    """La respuesta más reciente de cada persona."""
    return {f["tel"]: dict(f) for f in con.execute(
        "SELECT r.* FROM respuestas r JOIN (SELECT tel, MAX(id) AS id FROM respuestas GROUP BY tel) u ON u.id=r.id")}


def _bonita(r: dict) -> dict:
    return {**r, "motivo_txt": MOTIVOS.get(r["motivo"], r["motivo"]), "interes_txt": INTERES.get(r["interes"], r["interes"]),
            "fuente_txt": FUENTES.get(r["fuente"], r["fuente"])}


def resumen(dias: int = 90, ahora: float | None = None) -> dict:
    """Motivos (según la última respuesta de cada persona), respuestas por semana y la lista más reciente."""
    iniciar()
    ahora = ahora or time.time()
    desde = ahora - dias * DIA
    with db.conexion() as con:
        nombres = {f["tel"]: f["nombre"] for f in con.execute("SELECT tel, nombre FROM interesados")}
        nombres.update({f["tel"]: f["nombre"] for f in con.execute("SELECT tel, nombre FROM conductores")})
        conductores = {f["tel"] for f in con.execute("SELECT tel FROM conductores")}
        ult = {t: r for t, r in ultimas(con).items() if r["creado"] >= desde}
        todas = [dict(f) for f in con.execute("SELECT * FROM respuestas WHERE creado>=? ORDER BY id DESC", (desde,))]
    motivos = Counter(r["motivo"] for r in ult.values() if r["interes"] != "sigue")
    intereses = Counter(r["interes"] for r in ult.values())
    # Respuestas por semana (lunes a domingo), las últimas 8
    hoy = date.fromtimestamp(ahora)
    lun = hoy - timedelta(days=hoy.weekday())
    semanas = [(lun - timedelta(days=7 * i)).isoformat() for i in range(7, -1, -1)]
    por_sem = {s: Counter() for s in semanas}
    for r in todas:
        d = date.fromtimestamp(r["creado"])
        s = (d - timedelta(days=d.weekday())).isoformat()
        if s in por_sem:
            por_sem[s][r["interes"]] += 1
    lista = [{**_bonita(r), "nombre": nombres.get(r["tel"], ""), "conductor": r["tel"] in conductores,
              "actual": ult.get(r["tel"], {}).get("id") == r["id"]} for r in todas[:150]]
    return {"dias": dias, "personas": len(ult),
            "motivos": [{"clave": k, "titulo": MOTIVOS[k], "n": motivos.get(k, 0)} for k in MOTIVOS if motivos.get(k)],
            "intereses": {k: intereses.get(k, 0) for k in INTERES},
            "semanas": [{"semana": s, **{k: por_sem[s].get(k, 0) for k in INTERES}} for s in semanas],
            "lista": lista, "catalogo": {"motivos": MOTIVOS, "interes": INTERES, "fuentes": FUENTES}}


# ---------- rutas ----------
class Respuesta(BaseModel):
    motivo: str = Field(min_length=1, max_length=40)
    interes: str = Field(min_length=1, max_length=20)
    texto: str = Field(default="", max_length=500)
    fuente: str = Field(default="llamada", max_length=20)


def _tel(tel: str) -> str:
    tel = "".join(c for c in tel if c.isdigit())[-10:]
    if len(tel) != 10:
        raise HTTPException(400, "Celular inválido")
    return tel


@router.get("/admin/respuestas")
def ver(dias: int = 90, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return resumen(max(7, min(dias, 365)))


@router.post("/admin/conductor/{tel}/respuesta")
def nueva(tel: str, r: Respuesta, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    if r.motivo not in MOTIVOS or r.interes not in INTERES:
        raise HTTPException(400, "Elige el motivo y si sigue interesado")
    return registrar(_tel(tel), r.motivo, r.interes, r.texto, r.fuente if r.fuente in FUENTES and r.fuente != "zoe" else "llamada")


@router.delete("/admin/respuesta/{rid}")
def borrar(rid: int, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM respuestas WHERE id=?", (rid,))
    return {"ok": True}
