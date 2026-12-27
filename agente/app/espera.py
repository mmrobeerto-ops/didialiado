"""Lista de espera de autos: personas sin auto que quieren manejar con un auto de nuestros socios.

Gaxi las anota por WhatsApp con su nombre completo y su CURP (Jesús los necesita para darlas de alta en DiDi y
asignarles un auto), más zona, transmisión que manejan y si tienen licencia vigente. Jesús ve la lista en el panel
(sección «Lista de espera») y cambia el estatus cuando le asigna un auto o la descarta.
"""
import re
import time

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from . import db
from .equipo import _admin

router = APIRouter()

ESQUEMA = """
CREATE TABLE IF NOT EXISTS lista_espera (
  tel TEXT PRIMARY KEY, nombre TEXT, curp TEXT, zona TEXT, transmision TEXT, licencia TEXT, notas TEXT,
  estatus TEXT DEFAULT 'espera', creado REAL, actualizado REAL);
"""
CURP_RE = re.compile(r"^[A-Z][AEIOUX][A-Z]{2}\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])[HMX][A-Z]{2}[B-DF-HJ-NP-TV-Z]{3}[A-Z\d]\d$")
TRANSMISION = {"estandar": "Estándar", "automatico": "Automático", "ambos": "Los dos"}
LICENCIA = {"si": "Sí, vigente", "no": "No o vencida", "tramite": "En trámite"}
ESTATUS = {"espera": "En espera", "contactado": "Contactado", "asignado": "Ya tiene auto", "descartado": "Descartado"}


def iniciar():
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def limpiar_curp(curp: str) -> str:
    return "".join(c for c in (curp or "").upper() if c.isalnum())


def anotar(tel: str, nombre_completo: str, curp: str, zona: str, transmision: str, licencia: str = "si",
           notas: str = "") -> dict:
    """Anota (o actualiza) a la persona en la lista de espera. Pide CURP válida y nombre con al menos un apellido."""
    iniciar()
    curp = limpiar_curp(curp)
    nombre = " ".join((nombre_completo or "").split()).title()
    if len(nombre.split()) < 2:
        return {"ok": False, "falta": "nombre_completo", "mensaje": "Falta el nombre completo con apellidos."}
    if not CURP_RE.match(curp):
        return {"ok": False, "falta": "curp",
                "mensaje": "La CURP no tiene el formato correcto (son 18 letras y números). Pídele que la revise."}
    transmision = transmision if transmision in TRANSMISION else "ambos"
    licencia = licencia if licencia in LICENCIA else "si"
    ahora = time.time()
    with db.conexion() as con:
        ya = con.execute("SELECT 1 FROM lista_espera WHERE tel=?", (tel,)).fetchone()
        con.execute(
            """INSERT INTO lista_espera(tel,nombre,curp,zona,transmision,licencia,notas,estatus,creado,actualizado)
               VALUES (?,?,?,?,?,?,?,'espera',?,?)
               ON CONFLICT(tel) DO UPDATE SET nombre=excluded.nombre, curp=excluded.curp, zona=excluded.zona,
               transmision=excluded.transmision, licencia=excluded.licencia,
               notas=TRIM(COALESCE(lista_espera.notas,'') || ' ' || excluded.notas), actualizado=excluded.actualizado""",
            (tel, nombre, curp, (zona or "").strip()[:80], transmision, licencia, (notas or "").strip()[:300], ahora, ahora))
        lugar = con.execute("SELECT COUNT(*) AS n FROM lista_espera WHERE estatus='espera' AND creado <= "
                            "(SELECT creado FROM lista_espera WHERE tel=?)", (tel,)).fetchone()["n"]
    return {"ok": True, "lugar": lugar, "actualizado": bool(ya),
            "mensaje": f"Anotado en la lista de espera (lugar {lugar}). Jesús lo ve en su panel. "
                       "No repitas la CURP en el chat; si quieres confirmar, di solo los últimos 4 caracteres."}


def lista() -> list[dict]:
    iniciar()
    with db.conexion() as con:
        filas = con.execute("""SELECT l.*, i.nombre AS nombre_wa FROM lista_espera l LEFT JOIN interesados i ON i.tel=l.tel
                               ORDER BY CASE l.estatus WHEN 'espera' THEN 0 WHEN 'contactado' THEN 1 ELSE 2 END, l.creado""").fetchall()
    out = []
    for f in filas:
        d = dict(f)
        d["transmision_txt"] = TRANSMISION.get(d["transmision"], d["transmision"])
        d["licencia_txt"] = LICENCIA.get(d["licencia"], d["licencia"])
        d["estatus_txt"] = ESTATUS.get(d["estatus"], d["estatus"])
        out.append(d)
    return out


@router.get("/admin/espera")
def ver(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    filas = lista()
    cuenta = {k: sum(1 for f in filas if f["estatus"] == k) for k in ESTATUS}
    return {"lista": filas, "cuenta": cuenta, "estatus": ESTATUS}


class Cambio(BaseModel):
    estatus: str


@router.post("/admin/espera/{tel}")
def cambiar(tel: str, c: Cambio, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    if c.estatus not in ESTATUS:
        raise HTTPException(400, "Estatus inválido")
    iniciar()
    with db.conexion() as con:
        n = con.execute("UPDATE lista_espera SET estatus=?, actualizado=? WHERE tel=?", (c.estatus, time.time(), tel)).rowcount
    if not n:
        raise HTTPException(404, "No está en la lista")
    return ver(x_admin_key)


@router.delete("/admin/espera/{tel}")
def borrar(tel: str, x_admin_key: str | None = Header(default=None)):
    """Borra a la persona de la lista (por ejemplo, si pidió que se borren sus datos)."""
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM lista_espera WHERE tel=?", (tel,))
    return ver(x_admin_key)
