"""Prospectos con auto: van primero.

Quien le dice a Gaxi que tiene auto puede empezar a manejar en cuanto DiDi lo apruebe, así que:
- Gaxi le avisa a Jesús por WhatsApp en cuanto lo registra (una sola vez por persona), para que le llame rápido.
- El panel los muestra arriba de todo, del que lleva más tiempo esperando al más nuevo, con botones de llamar,
  WhatsApp y "Ya le llamé".
"""
import json
import re
import time

from fastapi import APIRouter, Header
from pydantic import BaseModel, Field

from . import db, filtro_socio, whatsapp
from .config import CFG
from .equipo import _admin

router = APIRouter()
COLUMNAS = {"aviso_auto": "REAL", "llamado": "REAL", "llamado_nota": "TEXT", "mejor_hora": "TEXT"}


def iniciar():
    with db.conexion() as con:
        hay = {c["name"] for c in con.execute("PRAGMA table_info(interesados)")}
        for col, tipo in COLUMNAS.items():
            if col not in hay:
                con.execute(f"ALTER TABLE interesados ADD COLUMN {col} {tipo}")
    filtro_socio.iniciar()


def avisar(tel: str) -> bool:
    """Le avisa a Jesús que un prospecto con auto está listo para llamada. Solo la primera vez."""
    iniciar()
    with db.conexion() as con:
        i = con.execute("SELECT * FROM interesados WHERE tel=?", (tel,)).fetchone()
        if not i or i["tiene_auto"] != "Sí" or i["aviso_auto"]:
            return False
        if con.execute("SELECT 1 FROM conductores WHERE tel=?", (tel,)).fetchone():
            return False  # ya maneja con nosotros
        con.execute("UPDATE interesados SET aviso_auto=? WHERE tel=?", (time.time(), tel))
    if not CFG.asesor_tel:
        return False
    from .buscar import es_jesus
    if es_jesus(tel):
        return False
    datos = " · ".join(x for x in [i["nombre"] or "", i["zona"] or "", (i["notas"] or "").strip()[:150],
                                   f"Mejor hora: {i['mejor_hora']}" if i["mejor_hora"] else ""] if x)
    from . import plantillas
    plantilla = plantillas.activa("aviso_cliente")
    if plantilla and whatsapp.enviar_plantilla(CFG.asesor_tel, plantilla, [tel, f"🚗 PRIORIDAD: tiene auto, llámale ya · {datos}"[:500]]):
        return True
    return whatsapp.enviar_texto(CFG.asesor_tel, "\n".join([
        "🚗 PRIORIDAD · Prospecto CON AUTO", f"Cel: {tel}", datos, "",
        f"Llámale ya: tel:+{whatsapp.a_wa(tel)}", "Cuando le llames, márcalo en el panel → Resumen → Llamar primero."]))


@router.get("/admin/con-auto")
def lista(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    ahora = time.time()
    with db.conexion() as con:
        filas = [dict(f) for f in con.execute(
            """SELECT i.tel, i.nombre, i.zona, i.notas, i.placa, i.mejor_hora, i.etapa, i.creado, i.aviso_auto,
                      i.llamado, i.llamado_nota, i.tiene_auto, i.filtro, i.filtro_ok, i.socio_dueno,
                      (SELECT MIN(ts) FROM mensajes m WHERE m.tel=i.tel AND m.rol='user') AS primer_mensaje
               FROM interesados i
               WHERE (i.tiene_auto='Sí' OR i.filtro_ok=1 OR i.socio_dueno IS NOT NULL) AND i.tel NOT IN (SELECT tel FROM conductores)
                 AND (i.llamado IS NULL OR i.llamado > ?)
               ORDER BY COALESCE(i.aviso_auto, i.creado)""", (ahora - 7 * 86400,))]
    for f in filas:
        f["tipo"] = "socio" if f["socio_dueno"] else "auto" if f["tiene_auto"] == "Sí" else "filtro"
        if f["socio_dueno"]:
            f["socio_txt"] = filtro_socio.resumen_dueno(json.loads(f["socio_dueno"]))
        if f["filtro"]:
            f["filtro_txt"] = filtro_socio.resumen(json.loads(f["filtro"]))
        desde = f["aviso_auto"] or f["creado"] or ahora
        f["minutos_esperando"] = int((ahora - desde) / 60)
    pend = [f for f in filas if not f["llamado"]]
    hechos = sorted((f for f in filas if f["llamado"]), key=lambda f: -f["llamado"])
    return {"pendientes": pend, "llamados": hechos, "total_pendientes": len(pend)}


@router.delete("/admin/con-auto/{tel}")
def eliminar(tel: str, x_admin_key: str | None = Header(default=None)):
    """Quita a la persona de los prospectos (y de «Llamar primero»). No borra su plática ni sus datos de conductor."""
    _admin(x_admin_key)
    iniciar()
    tel = re.sub(r"\D", "", tel)[-10:]
    with db.conexion() as con:
        con.execute("DELETE FROM interesados WHERE tel=?", (tel,))
    return lista(x_admin_key)


class Llamado(BaseModel):
    nota: str = Field(default="", max_length=300)
    deshacer: bool = False


@router.post("/admin/con-auto/{tel}/llamado")
def marcar(tel: str, datos: Llamado, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    tel = re.sub(r"\D", "", tel)[-10:]
    with db.conexion() as con:
        if datos.deshacer:
            con.execute("UPDATE interesados SET llamado=NULL, llamado_nota=NULL WHERE tel=?", (tel,))
        else:
            con.execute("UPDATE interesados SET llamado=?, llamado_nota=? WHERE tel=?",
                        (time.time(), " ".join(datos.nota.split())[:300] or None, tel))
    return lista(x_admin_key)
