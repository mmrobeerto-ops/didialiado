"""Recordatorios de registro: a quién escribirle para que termine su alta con DiDi y cuántas veces ya se le escribió.

Grupos (del más fácil de convertir al más difícil):
- listo:       ya puede manejar y no ha hecho su primer viaje (el primer viaje paga el bono de DiDi)
- registro:    empezó el registro en DiDi y le faltan documentos
- rechazado:   DiDi le rechazó el registro o un documento
- sin_empezar: habló con Zoe o llenó la página, pero no aparece en el reporte de DiDi

Cada persona recibe máximo 3 recordatorios ("toques"), con al menos 2 días entre uno y otro. Quien contesta NO
a un recordatorio sale de la lista y no se le vuelve a escribir.
"""
import time

from fastapi import APIRouter, Header, HTTPException

from . import db
from .config import CFG
from .equipo import _admin
from .seguimiento import iniciar as iniciar_seguimiento

router = APIRouter()

GRUPOS = {
    "listo": "Listos sin primer viaje",
    "registro": "Registro a la mitad",
    "rechazado": "Rechazados por DiDi",
    "sin_empezar": "No han empezado su registro",
}
MAX_TOQUES = 3
DIAS_ENTRE_TOQUES = 2
FRASE_SALIDA = "respóndeme NO"  # va en el último recordatorio
DIA = 86400

ESQUEMA = """
CREATE TABLE IF NOT EXISTS no_recordar (tel TEXT PRIMARY KEY, creado REAL);
"""


def iniciar():
    iniciar_seguimiento()  # tablas dia_lista y contactos
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def _tel(tel: str) -> str:
    tel = "".join(c for c in tel if c.isdigit())[-10:]
    if len(tel) != 10:
        raise HTTPException(400, "Celular inválido")
    return tel


def lista(ahora: float | None = None) -> dict:
    ahora = ahora or time.time()
    iniciar()
    with db.conexion() as con:
        fuera = {f["tel"] for f in con.execute("SELECT tel FROM no_recordar")}
        en_didi = {f["tel"] for f in con.execute("SELECT tel FROM conductores")}
        personas = []
        for f in con.execute("SELECT tel, nombre, grupo, detalle FROM dia_lista WHERE grupo IN ('listo','registro','rechazado')"):
            personas.append({"tel": f["tel"], "nombre": f["nombre"], "grupo": f["grupo"], "detalle": f["detalle"], "desde": None,
                             "recordatorios_zoe": 0, "ultimo_zoe": None})
            en_didi.add(f["tel"])
        for f in con.execute("""SELECT tel, nombre, zona, tiene_auto, creado, liga_enviada, registro_llenado, recordatorios,
                                       ultimo_recordatorio FROM interesados WHERE estatus_didi IS NULL"""):
            if f["tel"] in en_didi:
                continue
            det = [f["zona"] or "", "con auto" if f["tiene_auto"] == "Sí" else "sin auto" if f["tiene_auto"] == "No" else ""]
            if f["registro_llenado"]:
                det.append("dice que ya llenó el formulario")
            elif f["liga_enviada"]:
                det.append("ya tiene la liga")
            personas.append({"tel": f["tel"], "nombre": f["nombre"], "grupo": "sin_empezar",
                             "detalle": " · ".join(x for x in det if x), "desde": f["creado"],
                             "recordatorios_zoe": f["recordatorios"] or 0, "ultimo_zoe": f["ultimo_recordatorio"]})
        grupos = {g: {"titulo": t, "lista": []} for g, t in GRUPOS.items()}
        for p in personas:
            if p["tel"] in fuera:
                continue
            c = con.execute("SELECT COUNT(*) n, MAX(creado) t FROM contactos WHERE tel=?", (p["tel"],)).fetchone()
            r = con.execute("SELECT MAX(ts) t FROM mensajes WHERE tel=? AND rol='user'", (p["tel"],)).fetchone()
            toques = (c["n"] or 0) + p.pop("recordatorios_zoe")
            ultimo = max(x for x in (c["t"], p.pop("ultimo_zoe"), 0) if x is not None) or None
            p.update({
                "toques": toques, "ultimo": ultimo,
                "respondio": bool(ultimo and r["t"] and r["t"] > ultimo),
                "con_jesus": db.en_pausa(p["tel"]),
                "toca_hoy": toques < MAX_TOQUES and (not ultimo or ahora - ultimo >= DIAS_ENTRE_TOQUES * DIA),
            })
            grupos[p["grupo"]]["lista"].append(p)
    for g in grupos.values():  # primero a quien le toca hoy, luego los que tienen menos mensajes
        g["lista"].sort(key=lambda p: (not p["toca_hoy"], p["toques"], -(p["desde"] or 0)))
    return {"grupos": grupos, "liga": CFG.registro_url, "plantilla_zoe": bool(CFG.plantilla_seguimiento), "max_toques": MAX_TOQUES, "dias_entre_toques": DIAS_ENTRE_TOQUES,
            "frase_salida": FRASE_SALIDA, "pendientes_hoy": sum(p["toca_hoy"] for g in grupos.values() for p in g["lista"])}


def registrar_envio(tel: str, grupo: str) -> None:
    iniciar()
    with db.conexion() as con:
        con.execute("INSERT INTO contactos(tel, grupo, creado) VALUES (?,?,?)", (tel, grupo, time.time()))


def contesto_no(tel: str, texto: str) -> bool:
    """True si respondió NO justo después de un recordatorio que le ofrecía salirse."""
    if texto.strip().strip(".!¡ ").lower() not in {"no", "no gracias", "no, gracias", "ya no", "no me interesa"}:
        return False
    with db.conexion() as con:
        f = con.execute("SELECT rol, contenido, ts FROM mensajes WHERE tel=? ORDER BY id DESC LIMIT 1", (tel,)).fetchone()
    return bool(f and f["rol"] == "assistant" and FRASE_SALIDA in f["contenido"] and time.time() - f["ts"] < 7 * DIA)


def no_recordar(tel: str) -> None:
    iniciar()
    with db.conexion() as con:
        con.execute("INSERT OR REPLACE INTO no_recordar(tel, creado) VALUES (?,?)", (tel, time.time()))


@router.get("/admin/recordatorios")
def ver(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return lista()


@router.post("/admin/recordatorios/{tel}/enviado")
def enviado(tel: str, grupo: str = "", x_admin_key: str | None = Header(default=None)):
    """El panel abrió WhatsApp con el recordatorio: cuenta como un toque."""
    _admin(x_admin_key)
    registrar_envio(_tel(tel), grupo if grupo in GRUPOS else "")
    return {"ok": True}


@router.post("/admin/recordatorios/{tel}/quitar")
def quitar(tel: str, x_admin_key: str | None = Header(default=None)):
    """Ya no le interesa: no se le vuelve a escribir."""
    _admin(x_admin_key)
    no_recordar(_tel(tel))
    return {"ok": True}
