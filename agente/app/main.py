"""Servidor del agente: recibe el webhook de WhatsApp y contesta.

Arranque local:  uvicorn app.main:app --reload --port 8000
"""
import hmac
import logging
import os
import tempfile
import threading
import time

from fastapi import BackgroundTasks, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from . import asesor, agente, cuentas, db, equipo, reporte, whatsapp
from . import bonos, buscar, con_auto, reinicio, control, ganadores, comunidad, espera, gestion, puntos, motivos, plantillas, validacion, presupuesto, recordatorios
from . import seguimiento as seg_dia
from .config import CFG

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("main")
app = FastAPI(title="Agente Aliado Zona Este")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("ORIGENES_WEB", "https://didialiadotijuana.com,https://www.didialiadotijuana.com").split(","),
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type", "x-admin-key", "Authorization"])
_ULTIMOS: dict[str, float] = {}  # freno simple contra envíos repetidos desde la página
db.iniciar()
equipo.iniciar()
app.include_router(equipo.router)
cuentas.iniciar()
app.include_router(cuentas.router)
seg_dia.iniciar()
app.include_router(seg_dia.router)
presupuesto.iniciar()
app.include_router(presupuesto.router)
recordatorios.iniciar()
control.iniciar()
app.include_router(recordatorios.router)
app.include_router(control.router)
motivos.iniciar()
app.include_router(motivos.router)
app.include_router(plantillas.router)
validacion.iniciar()
app.include_router(validacion.router)
bonos.iniciar()
app.include_router(bonos.router)
app.include_router(buscar.router)
ganadores.iniciar()
app.include_router(ganadores.router)
app.include_router(gestion.router)
app.include_router(comunidad.router)
app.include_router(con_auto.router)
app.include_router(reinicio.router)
espera.iniciar()
app.include_router(espera.router)
puntos.iniciar()
app.include_router(puntos.router)
ADMIN_KEY = os.getenv("ADMIN_KEY", "")


@app.get("/")
def salud():
    return {"ok": True, "servicio": "agente-zona-este"}


@app.get("/webhook")
def verificar(request: Request):
    """Meta llama a esta URL una vez para confirmar el webhook."""
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == CFG.wa_verify_token:
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403, "Token de verificación inválido")


_CANDADOS: dict[str, threading.Lock] = {}
_CANDADOS_LOCK = threading.Lock()


def _candado(tel: str) -> threading.Lock:
    with _CANDADOS_LOCK:
        return _CANDADOS.setdefault(tel, threading.Lock())


def _atender(ev: dict):
    """Atiende un mensaje a la vez por número: si la persona manda dos mensajes seguidos, el segundo espera a que
    termine el primero y ya ve la respuesta en el historial (así Gaxi no saluda dos veces)."""
    with _candado(ev.get("tel", "")):
        _atender_uno(ev)


def _atender_uno(ev: dict):
    try:
        if buscar.es_jesus(ev["tel"]) and (q := buscar.pedido(ev["texto"])):
            whatsapp.enviar_texto(ev["tel"], buscar.texto_para_jesus(q))  # Jesús busca a alguien desde su WhatsApp
            return
        if buscar.es_jesus(ev["tel"]):
            for parte in asesor.responder(ev["tel"], ev["texto"]):  # Jesús pide ayuda: guía + mensaje para reenviar
                whatsapp.enviar_texto(ev["tel"], parte)
            return
        if presupuesto.es_baja(ev["texto"]):
            presupuesto.dar_de_baja(ev["tel"])
            whatsapp.enviar_texto(ev["tel"], "Listo, ya no te mandaremos avisos de avance. Si quieres volver a recibirlos, escribe ALTA AVISOS.")
            return
        if ev["texto"].strip().upper() == "ALTA AVISOS":
            presupuesto.dar_de_alta(ev["tel"])
            whatsapp.enviar_texto(ev["tel"], "¡Listo! Te volveremos a mandar tu avance cada semana 🚗")
            return
        if recordatorios.contesto_no(ev["tel"], ev["texto"]):
            motivos.registrar(ev["tel"], "sin_motivo", "no", ev["texto"], "zoe")
            resp = ("Entendido, ya no te escribiremos para el registro. Gracias por avisarnos 🙏 Si nos quieres contar por qué,"
                    " nos ayuda mucho a mejorar. Si cambias de opinión, aquí estamos.")
            db.guardar_mensaje(ev["tel"], "user", ev["texto"])
            db.guardar_mensaje(ev["tel"], "assistant", resp)
            whatsapp.enviar_texto(ev["tel"], resp)
            return
        try:  # avisa a Jesús de cada plática nueva, también si el chat está en pausa porque él lo atiende
            from . import herramientas
            herramientas.avisar_nuevo_cliente(ev["tel"], ev.get("nombre", ""), ev["texto"], ev.get("anuncio", ""),
                                              en_pausa=db.en_pausa(ev["tel"]))
        except Exception:  # el aviso nunca debe impedir que Gaxi conteste
            log.exception("No se pudo avisar a Jesús del cliente %s", ev.get("tel"))
        if db.en_pausa(ev["tel"]):
            log.info("Chat %s en pausa (lo atiende Jesús)", ev["tel"])
            db.guardar_mensaje(ev["tel"], "user", ev["texto"])
            return
        texto = agente.responder(ev["tel"], ev["texto"], ev.get("nombre", ""))
        if texto:
            whatsapp.enviar_texto(ev["tel"], texto)
    except Exception:  # nunca tirar el webhook
        log.exception("Error atendiendo mensaje de %s", ev.get("tel"))


def _aviso_no_entregado(ev: dict):
    """Si Meta no entregó un aviso a Jesús, lo anota para que el panel lo muestre. El caso típico es el código
    131047: Jesús no le ha escrito al número del negocio en 24 h y la plantilla de aviso todavía no está aprobada."""
    if not (CFG.asesor_tel and ev.get("tel") and ev["tel"][-10:] == CFG.asesor_tel[-10:]):
        return
    log.warning("Meta no entregó un aviso a Jesús: %s %s", ev.get("codigo"), ev.get("detalle"))
    with db.conexion() as con:
        con.execute("INSERT INTO avisos_fallidos(ts,codigo,detalle) VALUES (?,?,?)",
                    (time.time(), ev.get("codigo", ""), ev.get("detalle", "")))


FIRMA_SEGUIMIENTO = "Soy Jesús de Zona Este, tu aliado de DiDi"


def es_mensaje_de_seguimiento(tel: str, texto: str) -> bool:
    """El panel abre WhatsApp con un mensaje ya escrito y marca al chofer como contactado. Ese primer mensaje no
    significa que Jesús tomó la plática, así que no debe pausar a Gaxi."""
    if FIRMA_SEGUIMIENTO in (texto or ""):
        return True
    with db.conexion() as con:
        try:
            f = con.execute("SELECT MAX(creado) AS t FROM contactos WHERE tel=?", (tel,)).fetchone()
        except Exception:
            return False
    return bool(f and f["t"] and time.time() - f["t"] < 3 * 3600 and not db.en_pausa(tel))


@app.post("/webhook")
async def recibir(request: Request, tareas: BackgroundTasks, x_hub_signature_256: str | None = Header(default=None)):
    cuerpo = await request.body()
    clave = os.getenv("WA_WEBHOOK_KEY", "")
    if clave and not hmac.compare_digest(request.query_params.get("k", ""), clave):
        raise HTTPException(401, "Webhook sin clave válida")
    if not whatsapp.firma_valida(cuerpo, x_hub_signature_256):
        raise HTTPException(401, "Firma inválida")
    for ev in whatsapp.eventos(await request.json()):
        if ev["tipo"] == "eco_asesor":
            if es_mensaje_de_seguimiento(ev["tel"], ev.get("texto", "")):
                # Mensaje mandado desde el panel (Seguimiento): Gaxi sigue atendiendo y sabe qué se le dijo
                db.guardar_mensaje(ev["tel"], "assistant", "[Mensaje que Jesús le mandó] " + ev["texto"])
            else:
                # Jesús contestó desde su WhatsApp Business: el agente deja de responder en ese chat
                db.pausar(ev["tel"], CFG.horas_pausa, "Jesús respondió desde la app")
        elif ev["tipo"] == "estado_fallido":
            _aviso_no_entregado(ev)
        elif ev["tipo"] == "mensaje" and ev.get("id") and not db.ya_procesado(ev["id"]):
            tareas.add_task(_atender, ev)  # responder rápido 200 a Meta y contestar en segundo plano
    return {"ok": True}


class RegistroWeb(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    tel: str = Field(min_length=10, max_length=14)
    zona: str = Field(default="Tijuana", max_length=60)
    tiene_auto: str = Field(default="No sabe", max_length=10)


@app.post("/api/registro")
def registro_web(datos: RegistroWeb, request: Request):
    """Formulario de didialiadotijuana.com: guarda al interesado y marca que ya vio la liga oficial de DiDi."""
    tel = "".join(c for c in datos.tel if c.isdigit())[-10:]
    if len(tel) != 10:
        raise HTTPException(422, "Celular inválido")
    ip = request.client.host if request.client else "?"
    if time.time() - _ULTIMOS.get(ip + tel, 0) < 30:
        return {"ok": True}
    _ULTIMOS[ip + tel] = time.time()
    from . import herramientas
    herramientas.registrar_interesado(tel, datos.nombre.strip(), datos.zona, datos.tiene_auto, "Llegó por la página web")
    with db.conexion() as con:
        con.execute("UPDATE interesados SET origen='Página web' WHERE tel=? AND origen='Agente WhatsApp'", (tel,))
    herramientas.liga_enviada(tel)
    return {"ok": True}


def _admin(key: str | None):
    if not ADMIN_KEY or key != ADMIN_KEY:
        raise HTTPException(401, "Clave de administrador inválida")


@app.post("/admin/reporte")
async def subir_reporte(tareas: BackgroundTasks, archivo: UploadFile = File(...), x_admin_key: str | None = Header(default=None)):
    """Sube el Excel de Celia: curl -H 'x-admin-key: ...' -F archivo=@reporte.xlsx https://.../admin/reporte"""
    _admin(x_admin_key)
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
        f.write(await archivo.read())
        ruta = f.name
    try:
        res = reporte.importar(ruta, archivo.filename or "")
        if presupuesto.AVANCE_AUTO and plantillas.activa("avance"):
            tareas.add_task(presupuesto.enviar_avances)  # Gaxi manda a cada chofer su avance (1 vez por semana)
            res["avisos"] = "Gaxi está mandando los avances a los choferes"
        return res
    finally:
        os.unlink(ruta)  # el archivo con datos personales no se queda en el servidor


@app.get("/admin/interesados")
def ver_interesados(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    with db.conexion() as con:
        return [dict(r) for r in con.execute("SELECT * FROM interesados ORDER BY actualizado DESC").fetchall()]


@app.get("/admin/pendientes")
def pendientes(x_admin_key: str | None = Header(default=None)):
    """Escalamientos sin atender y solicitudes de inducción."""
    _admin(x_admin_key)
    with db.conexion() as con:
        return {"escalamientos": [dict(r) for r in con.execute("SELECT * FROM escalamientos WHERE atendido=0 ORDER BY creado DESC")],
                "induccion": [dict(r) for r in con.execute("SELECT * FROM induccion ORDER BY creado DESC LIMIT 50")]}


@app.get("/admin/seguimiento")
def seguimiento(x_admin_key: str | None = Header(default=None)):
    """Recibieron la liga oficial hace más de 24 h y todavía no aparecen en el reporte de DiDi."""
    _admin(x_admin_key)
    with db.conexion() as con:
        return [dict(r) for r in con.execute(
            """SELECT tel, nombre, zona, etapa, liga_enviada, registro_llenado, recordatorios FROM interesados
               WHERE liga_enviada IS NOT NULL AND estatus_didi IS NULL AND liga_enviada < ? ORDER BY liga_enviada""",
            (time.time() - 86400,))]


@app.post("/admin/seguimiento/enviar")
def enviar_seguimiento(x_admin_key: str | None = Header(default=None)):
    """Manda un recordatorio (máximo 2 por persona, uno cada 2 días) con la plantilla aprobada."""
    _admin(x_admin_key)
    plantilla = plantillas.activa("seguimiento")
    if not plantilla:
        raise HTTPException(400, "Meta todavía no aprueba la plantilla de recordatorio")
    enviados = 0
    with db.conexion() as con:
        filas = con.execute(
            """SELECT tel, nombre FROM interesados WHERE liga_enviada IS NOT NULL AND estatus_didi IS NULL
               AND liga_enviada < ? AND recordatorios < 2 AND (ultimo_recordatorio IS NULL OR ultimo_recordatorio < ?)
               AND tel NOT IN (SELECT tel FROM no_recordar) AND tel NOT IN (SELECT tel FROM conductores)""",
            (time.time() - 86400, time.time() - 2 * 86400)).fetchall()
        for f in filas:
            nombre = (f["nombre"] or "").split(" ")[0] or "hola"
            if whatsapp.enviar_plantilla(f["tel"], plantilla, [nombre]):
                con.execute("UPDATE interesados SET recordatorios=recordatorios+1, ultimo_recordatorio=? WHERE tel=?", (time.time(), f["tel"]))
                enviados += 1
    return {"enviados": enviados}


@app.get("/admin/wa_numeros")
def wa_numeros(x_admin_key: str | None = Header(default=None)):
    """Números de WhatsApp de otros países (por ejemplo +1), para que los enlaces del panel marquen bien."""
    _admin(x_admin_key)
    with db.conexion() as con:
        return {f["tel"]: f["wa"] for f in con.execute("SELECT tel, wa FROM wa_numeros")}


@app.post("/admin/reanudar/{tel}")
def reanudar(tel: str, tareas: BackgroundTasks, x_admin_key: str | None = Header(default=None)):
    """Vuelve a activar las respuestas automáticas en un chat."""
    _admin(x_admin_key)
    tel = "".join(c for c in tel if c.isdigit())[-10:]
    db.reanudar(tel)
    # Si el chofer escribió mientras Gaxi estaba en pausa y nadie le contestó, Gaxi le contesta ahora
    with db.conexion() as con:
        f = con.execute("SELECT id, rol, contenido, ts FROM mensajes WHERE tel=? ORDER BY id DESC LIMIT 1", (tel,)).fetchone()
        pendiente = f and f["rol"] == "user" and time.time() - f["ts"] < 24 * 3600
        if pendiente:
            con.execute("DELETE FROM mensajes WHERE id=?", (f["id"],))  # responder() lo vuelve a guardar
    if pendiente:
        tareas.add_task(_atender, {"tel": tel, "texto": f["contenido"]})
    return {"ok": True, "contesta_pendiente": bool(pendiente)}
