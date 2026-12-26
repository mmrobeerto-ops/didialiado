"""Plantillas de WhatsApp para que Gaxi escriba primero (fuera de la ventana de 24 h).

Meta solo deja que un negocio le escriba primero a alguien que no le ha escrito en 24 horas con una plantilla
aprobada. Desde el panel se crean en Meta (o en 360dialog) con un botón; cuando Meta las aprueba, Gaxi las usa sola.
Si en `.env` hay un nombre (WA_PLANTILLA_SEGUIMIENTO / WA_PLANTILLA_AVANCE), ese manda.
"""
import json
import logging
import re
import time

import httpx
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import db
from .config import CFG
from .equipo import _admin

log = logging.getLogger("plantillas")
router = APIRouter()

PLANTILLAS = {
    "seguimiento": {
        "titulo": "Recordatorio de registro",
        "nombre": "recordatorio_registro_ze3",  # sin liga (la manda solo Jesús); ze3 = ya dice Gaxi
        "categoria": "UTILITY",
        "cuerpo": ("Hola {{1}} 👋 Soy Gaxi de Aliado Zona Este, tu aliado de DiDi. Tu registro para manejar con DiDi sigue"
                   " pendiente.\n\n¿Te ayudamos a terminarlo? Contesta este mensaje y Jesús, tu asesor, te ayuda. Si ya no te"
                   " interesa, respóndeme NO y no te volvemos a escribir."),
        "ejemplo": ["Luis"],
    },
    "avance": {
        "titulo": "Avance hacia el premio",
        "nombre": "avance_premio_ze2",
        "categoria": "MARKETING",
        "cuerpo": ("¡Hola {{1}}! 🚗 Llevas {{2}}. Te faltan {{3}} para {{4}}. ¡Tú puedes! 💪 Pregúntale a Gaxi por tu avance"
                   " cuando quieras. Si no quieres estos avisos, responde BAJA."),
        "ejemplo": ["Luis", "120 viajes este mes", "230 viajes", "la Meta Plata (cargador o kit de limpieza)"],
    },
    "aviso_cliente": {
        "titulo": "Aviso a Jesús: Gaxi atiende a un cliente",
        "nombre": "aviso_cliente2",
        "categoria": "UTILITY",
        "cuerpo": ("🟢 Gaxi está atendiendo a un cliente. Cel: {{1}}. Detalle: {{2}}. Si quieres tomar la plática, contesta"
                   " desde la app del 663 148 5878."),
        "ejemplo": ["6641234567", "Juan · Cliente nuevo · Anuncio: Regresa a DiDi · Dijo: Hola, vi el anuncio"],
    },
    "aviso_asesor": {
        "titulo": "Aviso a Jesús: pasar con asesor",
        "nombre": "aviso_asesor",
        "categoria": "UTILITY",
        "cuerpo": "🔔 Pasar con asesor. Cliente: {{1}}. Motivo: {{2}}. Contesta desde la app del 663 148 5878.",
        "ejemplo": ["6641234567", "Pidió hablar con una persona"],
    },
}
ENV = {"seguimiento": lambda: CFG.plantilla_seguimiento, "avance": lambda: CFG.plantilla_avance,
       "aviso_cliente": lambda: CFG.plantilla_cliente, "aviso_asesor": lambda: CFG.plantilla_aviso}
REVISAR_CADA = 300  # segundos entre consultas a Meta del estado de una plantilla pendiente


def _ajustes() -> dict:
    with db.conexion() as con:
        con.execute("CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT)")
        f = con.execute("SELECT valor FROM ajustes WHERE clave='plantillas'").fetchone()
    return json.loads(f["valor"]) if f else {}


def _guardar(d: dict) -> None:
    with db.conexion() as con:
        con.execute("INSERT OR REPLACE INTO ajustes(clave, valor) VALUES ('plantillas', ?)", (json.dumps(d),))


def waba_id() -> str:
    import os
    return os.getenv("WA_WABA_ID", "") or _ajustes().get("waba_id", "")


def _api() -> tuple[str, dict] | None:
    """URL de plantillas y encabezados, o None si falta configuración."""
    if not CFG.wa_token:
        return None
    if CFG.wa_provider == "360dialog":
        return "https://waba-v2.360dialog.io/v1/configs/templates", {"D360-API-KEY": CFG.wa_token}
    w = waba_id()
    if not w:
        return None
    return f"https://graph.facebook.com/{CFG.graph_version}/{w}/message_templates", {"Authorization": f"Bearer {CFG.wa_token}"}


def texto(clave: str, variables: list[str]) -> str:
    """El mensaje tal como le llega a la persona (para guardarlo en la conversación)."""
    return re.sub(r"\{\{(\d+)\}\}", lambda m: variables[int(m.group(1)) - 1] if int(m.group(1)) <= len(variables) else "",
                  PLANTILLAS[clave]["cuerpo"])


def _consultar(nombre: str) -> dict | None:
    api = _api()
    if not api:
        return None
    url, h = api
    try:
        r = httpx.get(url, headers=h, params={"name": nombre, "fields": "name,status,rejected_reason,language,category"},
                      timeout=20)
        if r.status_code >= 300:
            log.error("Estado de plantilla %s: %s %s", nombre, r.status_code, r.text[:300])
            return None
        datos = r.json()
        lista = datos.get("data") or datos.get("waba_templates") or []
        return next((t for t in lista if t.get("name") == nombre), {"status": "NO_EXISTE"})
    except httpx.HTTPError as e:
        log.error("Error de red al consultar plantilla: %s", e)
        return None


def estado(clave: str, forzar: bool = False) -> dict:
    p = PLANTILLAS[clave]
    env = ENV[clave]()
    if env:
        return {"clave": clave, "nombre": env, "status": "APPROVED", "desde_env": True}
    aj = _ajustes()
    e = aj.get(clave, {})
    if e.get("status") != "APPROVED" and (forzar or time.time() - e.get("revisado", 0) > REVISAR_CADA):
        t = _consultar(p["nombre"])
        if t:
            e = {"status": t.get("status", "").upper(), "motivo": t.get("rejected_reason") or "",
                 "categoria": t.get("category", ""), "revisado": time.time()}
            aj[clave] = e
            _guardar(aj)
    return {"clave": clave, "nombre": p["nombre"], "status": e.get("status") or "NO_EXISTE", "motivo": e.get("motivo", ""),
            "desde_env": False}


def activa(clave: str) -> str:
    """Nombre de la plantilla aprobada, o '' si todavía no hay."""
    e = estado(clave)
    return e["nombre"] if e["status"] == "APPROVED" else ""


def crear(clave: str) -> dict:
    p = PLANTILLAS[clave]
    api = _api()
    if not api:
        raise HTTPException(400, "Falta el ID de la cuenta de WhatsApp Business (WABA ID) o el token de WhatsApp")
    url, h = api
    cuerpo = {"name": p["nombre"], "language": "es_MX", "category": p["categoria"], "allow_category_change": True,
              "components": [{"type": "BODY", "text": p["cuerpo"], "example": {"body_text": [p["ejemplo"]]}}]}
    try:
        r = httpx.post(url, headers=h, json=cuerpo, timeout=30)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"No hubo conexión con WhatsApp: {e}")
    d = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code >= 300:
        msg = (d.get("error") or {}).get("error_user_msg") or (d.get("error") or {}).get("message") or r.text[:300]
        log.error("Crear plantilla %s: %s %s", p["nombre"], r.status_code, r.text[:500])
        if "already" in msg.lower() or "ya existe" in msg.lower():
            return estado(clave, forzar=True)
        raise HTTPException(400, f"Meta no aceptó la plantilla: {msg}")
    aj = _ajustes()
    aj[clave] = {"status": (d.get("status") or "PENDING").upper(), "revisado": time.time()}
    _guardar(aj)
    return estado(clave)


# ---------- rutas ----------
def _avisos_fallidos(dias: int = 7) -> int:
    """Avisos a Jesús que Meta no entregó en los últimos días (casi siempre por la ventana de 24 h)."""
    from . import db
    import time
    try:
        with db.conexion() as con:
            f = con.execute("SELECT COUNT(*) AS n FROM avisos_fallidos WHERE ts > ?", (time.time() - dias * 86400,)).fetchone()
        return int(f["n"]) if f else 0
    except Exception:
        return 0


@router.get("/admin/plantillas")
def ver(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    return {"proveedor": CFG.wa_provider, "conectado": bool(CFG.wa_token), "waba_id": waba_id(),
            "necesita_waba": CFG.wa_provider != "360dialog",
            "avisos_fallidos": _avisos_fallidos(),
            "plantillas": [{**estado(k, forzar=True), "titulo": p["titulo"], "cuerpo": p["cuerpo"], "categoria": p["categoria"]}
                           for k, p in PLANTILLAS.items()]}


class Waba(BaseModel):
    waba_id: str = Field(min_length=5, max_length=30)


@router.post("/admin/plantillas/waba")
def poner_waba(w: Waba, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    v = "".join(c for c in w.waba_id if c.isdigit())
    if len(v) < 5:
        raise HTTPException(400, "El ID son solo números")
    aj = _ajustes()
    aj["waba_id"] = v
    _guardar(aj)
    return ver(x_admin_key)


@router.post("/admin/plantillas/{clave}/crear")
def crear_ruta(clave: str, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    if clave not in PLANTILLAS:
        raise HTTPException(404, "No existe esa plantilla")
    crear(clave)
    return ver(x_admin_key)
