"""Gaxi como apoyo de Jesús: cuando Jesús le escribe desde su número, le contesta dudas de soporte de DiDi
(recuperar cuentas, CURP ya registrada, bloqueos, documentos, billetera, flotillas, cómo escalar a DiDi Alianza).

La guía sale del material oficial de DiDi para aliados (prompts/soporte_didi.md). Nunca guarda ni repite
CURP, correos ni fotos: se tachan antes de mandarlos a Claude y no se guardan en la base.
"""
import logging
import re
import time
from collections import defaultdict, deque
from pathlib import Path

from .config import CFG

log = logging.getLogger("asesor")
_PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
GUIA = (_PROMPTS / "soporte_didi.md").read_text(encoding="utf-8")
PROMPT = ("Eres Gaxi y ahora hablas con **Jesús**, el asesor de DiDi Aliado Autorizado · Zona Este (Tijuana), por WhatsApp."
          " Él te pregunta cómo resolver casos de sus conductores. Contesta en español, corto y práctico (máximo 12 renglones),"
          " con pasos numerados y, si hace falta, el formato para escalar a DiDi Alianza. Usa solo esta guía; si algo no está,"
          " dilo y sugiere preguntarlo en el grupo de DiDi Alianza. No uses Markdown de títulos (#); usa *negritas* de WhatsApp.\n\n"
          + GUIA)

CURP = re.compile(r"\b[A-Z]{4}\d{6}[HMX][A-Z]{5}[A-Z0-9]\d\b", re.I)
CORREO = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
_HIST: dict[str, deque] = defaultdict(lambda: deque(maxlen=8))  # solo en memoria, se borra al reiniciar
_VIGENCIA = 2 * 3600  # una plática con Jesús se olvida tras 2 h sin mensajes
_ULTIMO: dict[str, float] = {}

AYUDA = ("🤖 *Soy Gaxi, tu apoyo.* Desde tu número puedes pedirme:\n"
         "• *busca* + nombre o celular → te digo dónde va esa persona.\n"
         "• Cualquier caso de soporte → te digo qué hacer y qué mandar a DiDi. Ejemplos:\n"
         "  «CURP ya registrada», «no le llega el SMS», «perdió su número», «cuenta bloqueada 999»,"
         " «no puede conectarse», «DiDi Mujer no aparece», «saldo negativo», «agregar auto», «robo de identidad».\n"
         "No me mandes CURP, INE ni fotos de documentos: esos van directo al grupo de DiDi Alianza.")

# Respuestas sin IA (pruebas y si Claude no está disponible): sección de la guía por palabras clave.
CASOS = [
    (r"curp.*(registrad|ocupad)|ya est[aá] registrad|n[uú]mero de identificaci", "### 1."),
    (r"recuper|perdi[oó] (su|el) (n[uú]mero|cel|tel)|cambi[oó] de (n[uú]mero|cel)|ya no tiene (el|su) n[uú]mero", "### 2."),
    (r"sms|c[oó]digo|no le llega", "### 3."),
    (r"didi mujer|mujer", "### 4."),
    (r"conectar|documento|licencia|vencid|pendiente", "### 5."),
    (r"clabe|retir|negativ|saldo|billetera|transferencia|pago", "### 6."),
    (r"auto|placa|moto|multimodal|veh[ií]culo", "### 7."),
    (r"bloque|999|suspend|bgc|antecedente", "### 8."),
    (r"robo|identidad|no reconoce|clonad", "### 9."),
    (r"pasajero|repartidor|pr[eé]stamo|finanzas|otra cuenta|ocupado", "### 10."),
    (r"flot|fleet", "### 11."),
    (r"registro|requisit|ine|pasaporte|foto de perfil|rfc|r[eé]gimen|625|seguro", "### 12."),
    (r"check|chatbot|bot de didi|lead", "### 13."),
    (r"[eé]lite|nivel|diamante|gasolina|puntos", "### 14."),
    (r"objeci|no tengo tiempo|uber|indrive|comisi[oó]n|miedo", "### 15."),
]


def tachar(texto: str) -> str:
    return CORREO.sub("[correo]", CURP.sub("[CURP]", texto or ""))


def seccion(marca: str) -> str:
    i = GUIA.find(marca)
    if i < 0:
        return ""
    j = GUIA.find("\n### ", i + 4)
    t = GUIA[i:j if j > 0 else None].strip()
    return re.sub(r"^### \d+\.\s*", "*", t, count=1).replace("\n", "*\n", 1).replace("**", "*")


def sin_ia(texto: str) -> str:
    t = (texto or "").lower()
    for patron, marca in CASOS:
        if re.search(patron, t):
            s = seccion(marca)
            if marca in ("### 1.", "### 2.", "### 5.", "### 9."):
                s += "\n\n" + seccion("### Cómo escalar")
            return s[:3500]
    return AYUDA


def responder(tel: str, texto: str) -> str:
    texto = (texto or "").strip()
    if re.fullmatch(r"(?i)(ayuda|men[uú]|hola|\?|qu[eé] puedes hacer\??)", texto):
        return AYUDA
    limpio = tachar(texto)
    aviso = "\n\n🔒 No guardé la CURP ni el correo; pégalos tú en el grupo de DiDi Alianza." if limpio != texto else ""
    if CFG.mock_llm or not CFG.anthropic_api_key:
        return sin_ia(limpio) + aviso
    ahora = time.time()
    if ahora - _ULTIMO.get(tel, 0) > _VIGENCIA:
        _HIST[tel].clear()
    _ULTIMO[tel] = ahora
    h = _HIST[tel]
    h.append({"role": "user", "content": limpio})
    msgs = list(h)
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    try:
        import anthropic
        r = anthropic.Anthropic(api_key=CFG.anthropic_api_key).messages.create(
            model=CFG.model, max_tokens=900, system=PROMPT, messages=msgs)
        resp = "\n".join(b.text for b in r.content if b.type == "text").strip() or sin_ia(limpio)
    except Exception:
        log.exception("Gaxi no pudo contestarle a Jesús")
        resp = sin_ia(limpio)
    resp = tachar(resp)
    h.append({"role": "assistant", "content": resp})
    return resp + aviso
