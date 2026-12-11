"""Validación de leads con el chatbot de DiDi para promotores.

Jesús le manda al chatbot de DiDi uno de 4 checks y el bot contesta si vale la pena reclutar a la persona:
  check 1: foto del rostro · check 2: foto del INE o CURP · check 3 <placa> · check 4 <CURP>
Respuestas típicas: "Cliente potencial, Nuevo" o "Lead potencial, DiDi Express, exconductor con 415 días sin conexión".

Aquí se guarda SOLO el resultado (nunca la CURP, el INE ni las fotos). Si no es potencial, sale de los recordatorios
y de "¿A quién llamo hoy?".
"""
import re
import time

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import db, recordatorios
from .equipo import _admin

router = APIRouter()

ESQUEMA = """
CREATE TABLE IF NOT EXISTS validaciones (id INTEGER PRIMARY KEY AUTOINCREMENT, tel TEXT NOT NULL, check_tipo INTEGER,
  resultado TEXT NOT NULL, tipo TEXT NOT NULL, producto TEXT, dias_sin_conexion INTEGER, respuesta_bot TEXT, creado REAL);
CREATE INDEX IF NOT EXISTS ix_validaciones_tel ON validaciones(tel, id);
"""
CHECKS = {1: "Foto de la persona", 2: "Foto del INE o CURP", 3: "Placa del vehículo", 4: "Número de CURP"}
RESULTADOS = {"potencial": "Lead potencial", "sin_potencial": "Sin potencial"}
TIPOS = {
    "nuevo": ("potencial", "Nuevo (no registrado)"),
    "exconductor": ("potencial", "Exconductor / inactivo"),
    "atascado": ("potencial", "Registro pausado o atascado"),
    "otro_potencial": ("potencial", "Otro"),
    "activo": ("sin_potencial", "Ya es conductor activo"),
    "consultado": ("sin_potencial", "Ya lo consultó otra persona"),
    "bgc": ("sin_potencial", "No aprobó antecedentes (BGC)"),
    "otro_sin": ("sin_potencial", "Otro"),
}
CURP_RE = re.compile(r"\b[A-Z]{4}\d{6}[HM][A-Z]{5}[A-Z0-9]\d\b", re.I)


def iniciar():
    recordatorios.iniciar()
    with db.conexion() as con:
        con.executescript(ESQUEMA)
        cols = {f["name"] for f in con.execute("PRAGMA table_info(interesados)")}
        if "placa" not in cols:
            con.execute("ALTER TABLE interesados ADD COLUMN placa TEXT")


def limpiar(texto: str) -> str:
    """Quita cualquier CURP que venga pegada en la respuesta del bot: no se guarda."""
    return CURP_RE.sub("[CURP]", (texto or "").strip())[:300]


def leer_respuesta(texto: str) -> dict:
    """Interpreta lo que contestó el chatbot ("Lead potencial, DiDi Express, exconductor con 415 días sin conexión")."""
    t = (texto or "").lower()
    out: dict = {}
    if re.search(r"\b(no|not|sin)\s+(potencial|potential)", t):
        out["resultado"] = "sin_potencial"
        out["tipo"] = ("bgc" if "bgc" in t or "antecedente" in t or "no aprobado" in t else
                       "activo" if "activo" in t else "consultado" if "consultad" in t else "otro_sin")
    elif "potencial" in t or "potential" in t:
        out["resultado"] = "potencial"
        out["tipo"] = ("exconductor" if "exconductor" in t or "inactivo" in t or "churn" in t else
                       "atascado" if "pausad" in t or "atascad" in t or "incomplet" in t else
                       "nuevo" if "nuevo" in t or "no registrado" in t else "otro_potencial")
    m = re.search(r"(\d+)\s*d[ií]as", t)
    if m:
        out["dias_sin_conexion"] = int(m.group(1))
    m = re.search(r"didi\s+(express|plus|moto|taxi|xl|entrega)", t)
    if m:
        out["producto"] = "DiDi " + m.group(1).capitalize()
    return out


def registrar(tel: str, check_tipo: int | None, tipo: str, producto: str = "", dias: int | None = None,
              respuesta_bot: str = "", placa: str = "") -> dict:
    iniciar()
    if tipo not in TIPOS:
        raise HTTPException(400, "Elige el resultado del chatbot")
    resultado = TIPOS[tipo][0]
    placa = re.sub(r"[^A-Z0-9]", "", (placa or "").upper())[:10]
    with db.conexion() as con:
        cur = con.execute("""INSERT INTO validaciones(tel, check_tipo, resultado, tipo, producto, dias_sin_conexion,
                             respuesta_bot, creado) VALUES (?,?,?,?,?,?,?,?)""",
                          (tel, check_tipo if check_tipo in CHECKS else None, resultado, tipo, (producto or "")[:40],
                           dias, limpiar(respuesta_bot), time.time()))
        if placa:
            con.execute("INSERT OR IGNORE INTO interesados(tel, creado, actualizado) VALUES (?,?,?)", (tel, time.time(), time.time()))
            con.execute("UPDATE interesados SET placa=? WHERE tel=?", (placa, tel))
        rid = cur.lastrowid
    if resultado == "sin_potencial":
        recordatorios.no_recordar(tel)
    return {"ok": True, "id": rid, "resultado": resultado}


def _bonita(v: dict) -> dict:
    return {**v, "resultado_txt": RESULTADOS.get(v["resultado"], v["resultado"]), "tipo_txt": TIPOS.get(v["tipo"], ("", v["tipo"]))[1],
            "check_txt": CHECKS.get(v["check_tipo"] or 0, "")}


def de(tel: str) -> list[dict]:
    iniciar()
    with db.conexion() as con:
        return [_bonita(dict(f)) for f in con.execute(
            "SELECT * FROM validaciones WHERE tel=? ORDER BY id DESC LIMIT 10", (tel,))]


def ultimas() -> dict[str, dict]:
    iniciar()
    with db.conexion() as con:
        return {f["tel"]: _bonita(dict(f)) for f in con.execute(
            "SELECT v.* FROM validaciones v JOIN (SELECT tel, MAX(id) id FROM validaciones GROUP BY tel) u ON u.id=v.id")}


def placa_de(tel: str) -> str:
    iniciar()
    with db.conexion() as con:
        f = con.execute("SELECT placa FROM interesados WHERE tel=?", (tel,)).fetchone()
    return (f and f["placa"]) or ""


# ---------- rutas ----------
class Validacion(BaseModel):
    check_tipo: int | None = Field(default=None, ge=1, le=4)
    tipo: str = Field(min_length=1, max_length=20)
    producto: str = Field(default="", max_length=40)
    dias_sin_conexion: int | None = Field(default=None, ge=0, le=20000)
    respuesta_bot: str = Field(default="", max_length=500)
    placa: str = Field(default="", max_length=15)


def _tel(tel: str) -> str:
    tel = "".join(c for c in tel if c.isdigit())[-10:]
    if len(tel) != 10:
        raise HTTPException(400, "Celular inválido")
    return tel


@router.post("/admin/conductor/{tel}/validacion")
def nueva(tel: str, v: Validacion, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return registrar(_tel(tel), v.check_tipo, v.tipo, v.producto, v.dias_sin_conexion, v.respuesta_bot, v.placa)


class Texto(BaseModel):
    texto: str = Field(max_length=500)


@router.post("/admin/validacion/leer")
def leer(t: Texto, x_admin_key: str | None = Header(default=None)):
    """Interpreta la respuesta pegada del chatbot para prellenar el formulario."""
    _admin(x_admin_key)
    return leer_respuesta(t.texto)


@router.get("/admin/validaciones")
def resumen(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    u = ultimas()
    cuenta: dict[str, int] = {}
    for v in u.values():
        cuenta[v["tipo"]] = cuenta.get(v["tipo"], 0) + 1
    return {"personas": len(u), "potenciales": sum(v["resultado"] == "potencial" for v in u.values()),
            "por_tipo": [{"clave": k, "resultado": r, "titulo": t, "n": cuenta.get(k, 0)} for k, (r, t) in TIPOS.items()],
            "checks": CHECKS, "tipos": {k: {"resultado": r, "titulo": t} for k, (r, t) in TIPOS.items()}}
