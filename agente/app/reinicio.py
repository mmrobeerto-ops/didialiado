"""Empezar de cero con las pláticas y los prospectos.

Borra las conversaciones de WhatsApp guardadas (lo que Gaxi recuerda de cada persona), los prospectos y todo su
seguimiento: «Llamar primero», pausas de Jesús, pendientes, inducciones, agenda, notas, motivos y recordatorios.

NO toca: conductores, viajes, pagos, premios, ganadores, cuentas/PIN, la lista de espera de autos, ni a quien
pidió que no le volvamos a escribir (no_recordar, sin_avisos): esas peticiones se respetan siempre.
"""
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from . import db
from .equipo import _admin

router = APIRouter()

TABLAS = {
    "mensajes": "Mensajes de WhatsApp guardados",
    "pausas": "Chats que atendía Jesús (pausas de Gaxi)",
    "interesados": "Prospectos (incluye «Llamar primero»)",
    "escalamientos": "Pendientes para Jesús",
    "induccion": "Solicitudes de inducción",
    "citas": "Agenda",
    "notas": "Notas de la ficha",
    "respuestas": "Motivos y respuestas registradas",
    "contactos": "Historial de recordatorios",
    "validaciones": "Validaciones de cuenta",
}


class Confirmacion(BaseModel):
    confirmar: str = ""


@router.post("/admin/reiniciar-prospectos")
def reiniciar(datos: Confirmacion, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    if datos.confirmar.strip().upper() != "BORRAR":
        raise HTTPException(400, "Escribe BORRAR para confirmar.")
    borrados = {}
    with db.conexion() as con:
        hay = {f["name"] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for t, nombre in TABLAS.items():
            if t in hay:
                borrados[nombre] = con.execute(f"DELETE FROM {t}").rowcount
    return {"ok": True, "borrados": borrados}
