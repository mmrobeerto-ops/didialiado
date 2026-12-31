"""Envío de mensajes y lectura de webhooks de WhatsApp (Cloud API de Meta o 360dialog)."""
import hashlib
import hmac
import logging

import httpx

from .config import CFG

log = logging.getLogger("whatsapp")
ENVIADOS: list[dict] = []  # en modo de prueba guarda aquí lo que se habría enviado


def _url_y_headers():
    if CFG.wa_provider == "360dialog":
        return "https://waba-v2.360dialog.io/messages", {"D360-API-KEY": CFG.wa_token}
    return (f"https://graph.facebook.com/{CFG.graph_version}/{CFG.wa_phone_number_id}/messages",
            {"Authorization": f"Bearer {CFG.wa_token}"})


def a_wa(tel10: str) -> str:
    """664... -> 52664... (formato internacional sin +). Si la persona escribió desde un número de otro
    país (por ejemplo +1 de Estados Unidos), se usa su número completo guardado al recibir su mensaje."""
    d = "".join(ch for ch in tel10 if ch.isdigit())
    if len(d) > 10 and not d.startswith("52"):
        return d
    if len(d) == 10:
        from . import db
        otro = db.wa_de(d)
        if otro:
            return otro
    return d if d.startswith("52") and len(d) >= 12 else "52" + d[-10:]


def enviar_texto(tel: str, texto: str) -> bool:
    cuerpo = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": a_wa(tel),
              "type": "text", "text": {"preview_url": True, "body": texto[:4000]}}
    if not CFG.wa_token:  # modo local / pruebas
        ENVIADOS.append(cuerpo)
        log.info("[simulado] a %s: %s", tel, texto)
        return True
    url, headers = _url_y_headers()
    try:
        r = httpx.post(url, json=cuerpo, headers=headers, timeout=20)
        if r.status_code >= 300:
            log.error("Error al enviar a %s: %s %s", tel, r.status_code, r.text[:300])
            return False
        return True
    except httpx.HTTPError as e:
        log.error("Error de red al enviar: %s", e)
        return False


def enviar_plantilla(tel: str, plantilla: str, variables: list[str], idioma: str = "es_MX") -> bool:
    """Mensajes que inicia el negocio (fuera de la ventana de 24 h) requieren una plantilla aprobada por Meta."""
    cuerpo = {"messaging_product": "whatsapp", "to": a_wa(tel), "type": "template",
              "template": {"name": plantilla, "language": {"code": idioma},
                           "components": [{"type": "body", "parameters": [{"type": "text", "text": v} for v in variables]}]}}
    if not CFG.wa_token:
        ENVIADOS.append(cuerpo)
        return True
    url, headers = _url_y_headers()
    try:
        r = httpx.post(url, json=cuerpo, headers=headers, timeout=20)
        if r.status_code >= 300:
            log.error("Error al enviar plantilla %s a %s: %s %s", plantilla, tel, r.status_code, r.text[:300])
            return False
        return True
    except httpx.HTTPError as e:
        log.error("Error de red al enviar plantilla: %s", e)
        return False


def firma_valida(cuerpo: bytes, firma: str | None) -> bool:
    """Valida X-Hub-Signature-256 de Meta. Si no hay WA_APP_SECRET configurado, no valida."""
    if not CFG.wa_app_secret:
        return True
    if not firma or not firma.startswith("sha256="):
        return False
    esperado = hmac.new(CFG.wa_app_secret.encode(), cuerpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, firma.split("=", 1)[1])


def eventos(payload: dict):
    """Convierte el webhook en eventos simples.
    - {"tipo": "mensaje", "id", "tel", "nombre", "texto"}
    - {"tipo": "eco_asesor", "tel"}  -> Jesús contestó desde su app (Coexistence): el agente se pausa en ese chat.
    - {"tipo": "estado_fallido", "tel", "codigo", "detalle"} -> Meta no pudo entregar un mensaje nuestro.
    """
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            campo = change.get("field")
            v = change.get("value", {})
            if campo == "smb_message_echoes" or v.get("message_echoes"):
                for m in v.get("message_echoes", []):
                    yield {"tipo": "eco_asesor", "tel": str(m.get("to", ""))[-10:],
                           "texto": (m.get("text") or {}).get("body", "")}
                continue
            for st in v.get("statuses", []):  # Meta avisa si un mensaje nuestro no se pudo entregar
                if st.get("status") == "failed":
                    err = (st.get("errors") or [{}])[0]
                    yield {"tipo": "estado_fallido", "tel": str(st.get("recipient_id", ""))[-10:],
                           "codigo": str(err.get("code", "")),
                           "detalle": str(err.get("title") or err.get("message") or "")[:200]}
            nombres = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in v.get("contacts", [])}
            for m in v.get("messages", []):
                tipo = m.get("type")
                if tipo == "text":
                    texto = m.get("text", {}).get("body", "")
                elif tipo == "interactive":
                    i = m.get("interactive", {})
                    texto = (i.get("button_reply") or i.get("list_reply") or {}).get("title", "")
                elif tipo == "button":
                    texto = m.get("button", {}).get("text", "")
                elif tipo in ("image", "document"):
                    texto = "[La persona envió una imagen o documento. Si parece un documento personal (INE, licencia, CURP), no lo pidas ni lo repitas: dile que Jesús revisa documentos en persona.]"
                elif tipo == "audio":
                    texto = "[La persona envió una nota de voz. Pídele amablemente que escriba su mensaje.]"
                else:
                    texto = f"[Mensaje de tipo {tipo}]"
                ref = m.get("referral") or {}  # viene cuando la persona escribe desde un anuncio de Facebook/Instagram
                anuncio = (ref.get("headline") or ref.get("body") or "").strip() if ref else ""
                if ref and not anuncio:
                    anuncio = f"anuncio {ref.get('source_id', '')}".strip()
                if str(m.get("from", ""))[:2] != "52":
                    from . import db
                    db.guardar_wa(m.get("from", ""))
                yield {"tipo": "mensaje", "id": m.get("id"), "tel": str(m.get("from", ""))[-10:],
                       "nombre": nombres.get(m.get("from"), ""), "texto": texto, "anuncio": anuncio[:120]}
