"""El agente: arma el contexto, llama a Claude con herramientas y devuelve la respuesta."""
import json
import time
import re
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import db, herramientas
from .config import CFG

log = logging.getLogger("agente")
_PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
PROMPT = (_PROMPTS / "sistema.md").read_text(encoding="utf-8")
if (_PROMPTS / "dudas_conductores.md").exists():  # guía de dudas de la app; Jesús la puede ir completando
    PROMPT = PROMPT.replace("\nHoy es {fecha_hoy}", "\n" + (_PROMPTS / "dudas_conductores.md").read_text(encoding="utf-8")
                            + "\nHoy es {fecha_hoy}")
MAX_VUELTAS = 5  # máximo de llamadas a herramientas por mensaje


def _sistema(tel: str, nombre_wa: str) -> str:
    hoy = datetime.now(ZoneInfo(CFG.tz)).strftime("%A %d de %B de %Y, %H:%M")
    extra = f"\n\nEl número de quien escribe termina en {tel[-4:]}."
    if nombre_wa:
        extra += f" Su nombre en WhatsApp es «{nombre_wa}» (confírmalo antes de usarlo)."
    if _es_conductor(tel):
        extra += (" Este número es de un conductor del equipo: usa `consultar_mis_viajes` y recuérdale lo que puede ganar"
                  " en su etapa (ver «Recordarle a cada chofer lo que puede ganar»).")
    notas = _notas(tel)
    if notas:
        extra += ("\n\nNotas internas del equipo sobre esta persona (de la más nueva a la más vieja). Úsalas solo como"
                  " contexto para no preguntar lo que ya sabemos; no las cites ni digas que existen: " + " | ".join(notas))
    return PROMPT.replace("{fecha_hoy}", hoy) + extra


def _es_conductor(tel: str) -> bool:
    try:
        with db.conexion() as con:
            return con.execute("SELECT 1 FROM conductores WHERE tel=?", (tel,)).fetchone() is not None
    except Exception:  # sin tabla todavía (antes del primer reporte)
        return False


def _notas(tel: str) -> list[str]:
    try:
        with db.conexion() as con:
            return [f["texto"] for f in con.execute("SELECT texto FROM notas WHERE tel=? ORDER BY id DESC LIMIT 5", (tel,))]
    except Exception:  # sin tabla todavía
        return []


def _cliente():
    import anthropic
    return anthropic.Anthropic(api_key=CFG.anthropic_api_key)


LIGA_RE = re.compile(r"\S*(?:didiglobal\.com|didi\.global|didi-food|99app)\S*", re.I)
SIN_LIGA = "Jesús te manda tu registro oficial de DiDi desde su WhatsApp"


def sin_liga(texto: str) -> str:
    """Gaxi nunca manda la liga de registro: solo Jesús, desde su número (DiDi pidió quitarla porque la pueden clonar)."""
    if CFG.registro_url:
        texto = texto.replace(CFG.registro_url, SIN_LIGA)
    return LIGA_RE.sub(SIN_LIGA, texto)


def responder(tel: str, texto: str, nombre_wa: str = "") -> str:
    """Devuelve el texto a enviar. Guarda el historial (solo texto) en la base."""
    db.guardar_mensaje(tel, "user", texto)
    mensajes = _ordenar(db.historial(tel, CFG.historial_max))

    if CFG.mock_llm:
        respuesta = sin_liga(_simulado(tel, texto))
        db.guardar_mensaje(tel, "assistant", respuesta)
        return respuesta

    try:
        respuesta = _con_la_ia(tel, nombre_wa, mensajes)
    except Exception:  # sin esto la persona se queda sin respuesta y nadie se entera
        log.exception("Gaxi no pudo contestar a %s", tel)
        respuesta = ""
        try:
            herramientas.pasar_con_asesor(tel, "Gaxi tuvo un error al contestar: contéstale tú")
        except Exception:
            log.exception("Tampoco se pudo avisar a Jesús del error con %s", tel)
        respuesta = "¡Hola! Ya le pasé tu mensaje a Jesús, de nuestro equipo, y en cuanto pueda te escribe 🙌"
        db.guardar_mensaje(tel, "assistant", respuesta)
        return respuesta
    respuesta = sin_liga(respuesta)
    db.guardar_mensaje(tel, "assistant", respuesta)
    return respuesta


def _ordenar(mensajes: list[dict]) -> list[dict]:
    """La API exige que la plática empiece con la persona. Además junta mensajes seguidos del mismo lado
    (pasa cuando alguien manda dos mensajes rápido y se contestaron por separado)."""
    while mensajes and mensajes[0]["role"] != "user":
        mensajes = mensajes[1:]
    out: list[dict] = []
    for m in mensajes:
        if out and out[-1]["role"] == m["role"] and isinstance(out[-1]["content"], str) and isinstance(m["content"], str):
            out[-1] = {"role": m["role"], "content": out[-1]["content"] + "\n\n" + m["content"]}
        else:
            out.append(dict(m))
    return out


def _crear(cliente, **kw):
    """Llama a la IA; si falla por algo pasajero (red, saturación), reintenta una vez."""
    try:
        return cliente.messages.create(**kw)
    except Exception as e:
        log.warning("La IA falló (%s), reintento en 3 s", type(e).__name__)
        time.sleep(3)
        return cliente.messages.create(**kw)


def _con_la_ia(tel: str, nombre_wa: str, mensajes: list[dict]) -> str:
    cliente, sistema = _cliente(), _sistema(tel, nombre_wa)
    respuesta = ""
    for _ in range(MAX_VUELTAS):
        r = _crear(cliente, model=CFG.model, max_tokens=600, system=sistema,
                   tools=herramientas.SCHEMAS, messages=mensajes)
        textos = [b.text for b in r.content if b.type == "text"]
        usos = [b for b in r.content if b.type == "tool_use"]
        if not usos:
            respuesta = "\n".join(textos).strip()
            break
        mensajes.append({"role": "assistant", "content": [b.model_dump() for b in r.content]})
        resultados = []
        for u in usos:
            salida = herramientas.ejecutar(u.name, tel, u.input)
            log.info("herramienta %s(%s) -> %s", u.name, u.input, salida)
            resultados.append({"type": "tool_result", "tool_use_id": u.id, "content": json.dumps(salida, ensure_ascii=False)})
        mensajes.append({"role": "user", "content": resultados})
    if not respuesta:
        respuesta = "Déjame pasarle tu mensaje a Jesús para que te ayude directamente 🙌"
        herramientas.pasar_con_asesor(tel, "El agente no pudo resolver la conversación")
    return respuesta


def _simulado(tel: str, texto: str) -> str:
    """Respuestas fijas para probar el flujo completo sin llamar a la API."""
    t = texto.lower()
    if "viajes" in t and ("llevo" in t or "cuántos" in t or "cuantos" in t):
        d = herramientas.consultar_mis_viajes(tel)
        if not d["encontrado"]:
            return d["mensaje"]
        p = d["puntos"]
        sig = p["siguiente"]
        falta = f" Te faltan {sig['faltan']:,} para tu {sig['premio'].lower()}." if sig else ""
        return (f"Hola {d['nombre']}, este mes llevas {d['viajes_mes']} viajes (datos al {d['datos_al']}). "
                f"Tienes {p['saldo']:,} puntos.{falta}")
    if "persona" in t or "jesús" in t or "jesus" in t or "asesor" in t:
        herramientas.pasar_con_asesor(tel, "Pidió hablar con una persona")
        return "Ya le avisé a Jesús, en un momento te escribe 🙌"
    if "soy" in t and ("auto" in t or "carro" in t):
        nombre = texto.split("soy", 1)[1].split(",")[0].strip().title() or "Sin nombre"
        herramientas.registrar_interesado(tel, nombre, "Tijuana", "Sí" if " no " not in f" {t} " else "No", "Registro desde prueba")
        return f"¡Gracias, {nombre}! Ya te registré. ¿Prefieres cita en la oficina o videollamada con Jesús?"
    return "¡Hola! Soy Gaxi, de DiDi Aliado Autorizado · Zona Este 👋 ¿Quieres registrarte para manejar con DiDi o ya manejas con nosotros?"
