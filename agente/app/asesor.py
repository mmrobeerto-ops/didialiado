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
SEP = "===MENSAJE==="
_PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
GUIA = (_PROMPTS / "soporte_didi.md").read_text(encoding="utf-8")
PROMPT = ("Eres Gaxi y ahora hablas con **Jesús**, el asesor de DiDi Aliado Autorizado · Zona Este (Tijuana), por WhatsApp."
          " Él te pregunta cómo resolver casos de sus conductores. Contesta en español, corto y práctico (máximo 12 renglones),"
          " con pasos numerados y, si hace falta, el formato para escalar a DiDi Alianza. Usa solo esta guía; si algo no está,"
          " dilo y sugiere preguntarlo en el grupo de DiDi Alianza. No uses Markdown de títulos (#); usa *negritas* de WhatsApp.\n\n"
          "**Siempre** termina con un mensaje listo para que Jesús se lo reenvíe al conductor o cliente: escribe una línea que diga"
          f" exactamente {SEP} y debajo solo ese mensaje. Escríbelo como si fuera Jesús (primera persona), cálido, en tú, de 3 a 6"
          " renglones, con los pasos que el conductor sí puede hacer en su app y qué necesitas de él (por ejemplo, la captura del"
          " error). Si Jesús te dio el nombre, úsalo. En ese mensaje nunca pidas CURP, INE ni fotos de documentos por WhatsApp, ni"
          " mandes ligas, ni prometas montos o tiempos que no estén en la guía.\n\n"
          + GUIA)

CURP = re.compile(r"\b[A-Z]{4}\d{6}[HMX][A-Z]{5}[A-Z0-9]\d\b", re.I)
CORREO = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
_HIST: dict[str, deque] = defaultdict(lambda: deque(maxlen=8))  # solo en memoria, se borra al reiniciar
_VIGENCIA = 2 * 3600  # una plática con Jesús se olvida tras 2 h sin mensajes
_ULTIMO: dict[str, float] = {}

AYUDA = ("🤖 *Soy Gaxi, tu apoyo.* Desde tu número puedes pedirme:\n"
         "• *busca* + nombre o celular → te digo dónde va esa persona.\n"
         "• Cualquier caso de soporte → te digo qué hacer, qué mandar a DiDi y te paso *el mensaje listo para reenviarle*"
         " al conductor. Si me dices su nombre, lo personalizo. Ejemplos:\n"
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


# Mensaje sugerido para el conductor, por caso (sin IA). Jesús lo reenvía tal cual.
MENSAJES = {
    "### 1.": ("Hola 👋 Ese aviso de «CURP ya registrada» casi siempre es porque ya tienes una cuenta de DiDi de antes, aunque no la"
               " hayas terminado. ¿Alguna vez descargaste DiDi o empezaste un registro? Si sí, la recuperamos: en la pantalla de inicio,"
               " abajo en gris, toca «Recuperar cuenta original». Si te marca error, mándame captura de esa pantalla y yo lo reviso con DiDi 🙌"),
    "### 2.": ("Hola 👋 Vamos a recuperar tu cuenta: abre DiDi Conductor y abajo, en gris, toca «Recuperar cuenta original». Escribe tu CURP"
               " toda en MAYÚSCULAS y haz la verificación de rostro con buena luz y sin gorra ni lentes. Luego pon tu número nuevo."
               " Si te marca error, no lo intentes muchas veces (se bloquea 24 h): mándame captura y lo vemos con DiDi."),
    "### 3.": ("Hola 👋 Si no te llega el SMS: escribe tu número, espera a que termine el tiempo y toca «Cambiar canal de recepción»."
               " Ahí puedes pedir el código por llamada, WhatsApp o correo. Ya que entres, agrega tu correo en Configuración para que no"
               " vuelva a pasar."),
    "### 4.": ("Hola 👋 DiDi Mujer se activa en Preferencias → Configuración de los viajes → DiDi Mujer. A veces aparece hasta después de"
               " 2 o 3 viajes en Express. Si ya los hiciste y no te sale, avísame y pido a DiDi que revise tu cuenta."),
    "### 5.": ("Hola 👋 Cuando dice «No es posible conectarse» casi siempre es un documento vencido. Toca el aviso rojo o entra a Menú →"
               " tu foto → Configuración → Documentos pendientes y sube el que te pida (normalmente la licencia). Revisa también en"
               " Autos que tu carro tenga la palomita verde. Si sigue igual, mándame captura."),
    "### 6.": ("Hola 👋 Tus ganancias las retiras en Ganancias → Saldo → Cobrar y llegan de 0 a 72 horas a tu CLABE (se registra en"
               " Ganancias → Cuenta bancaria). Si tienes saldo negativo, se paga desde $50 en Ganancias → Saldo → Pagar (tarjeta,"
               " transferencia u OXXO) con el monto exacto."),
    "### 7.": ("Hola 👋 Revisa en Menú → Configuración → Autos que el carro con el que manejas tenga la palomita verde. Si aparece otro"
               " auto que ya no usas, bórralo para que el pasajero vea la placa correcta y no te reporten."),
    "### 8.": ("Hola 👋 Lamento lo del bloqueo. Esos bloqueos solo los revisa DiDi, y la forma de pedir la revisión es desde tu app"
               " (centro de ayuda). Si es temporal, la app te dice cuándo termina. Mándame captura de lo que te aparece y te digo cómo"
               " apelar."),
    "### 9.": ("Hola 👋 Si no reconoces esa cuenta, hay que reportarlo como robo de identidad en persona en el Centro de Conductores de"
               " DiDi. Lleva tu INE, tu licencia, tu número y tu correo; si tienes denuncia ante la fiscalía, llévala también. No"
               " tienes que pagar nada de esa cuenta. Yo te acompaño en el proceso."),
    "### 10.": ("Hola 👋 Tu número está ocupado en otra app de DiDi (pasajero, repartidor o préstamos). Hay que borrar esa cuenta"
                " primero: en DiDi Pasajero es Mi perfil → Editar → Eliminar mi cuenta. Si es otra, dime cuál y te paso los pasos."),
    "### 11.": ("Hola 👋 Para manejar con tu cuenta de flotilla no tienes que borrar nada: en DiDi Fleet entra a Mi perfil → Mis"
                " documentos y sube tu licencia. Ya aprobada, entras a DiDi Conductor con la misma cuenta."),
    "### 12.": ("Hola 👋 Para registrarte necesitas tu INE (por el frente), licencia vigente de automovilista o chofer, tarjeta de"
                " circulación de uso particular y una foto de frente, sin lentes oscuros ni gorra. Los subes en la app DiDi Conductor."
                " ¿Te ayudo a subirlos hoy?"),
    "### 14.": ("Hola 👋 En DiDi Élite, cada día 1 la app te pone un nivel según tus kilómetros, tus viajes terminados y tu"
                " calificación. Según tu nivel tienes Puntos DiDi y descuento en gasolina. Lo ves en Menú → Sistema de niveles."),
    "### 15.": ("Hola 👋 Te entiendo. Con DiDi tú decides cuándo te conectas, aunque sea antes o después de tu trabajo, y no tienes"
                " que dejar otra app. Los primeros 28 días tienes 0% de comisión. ¿Te ayudo a subir tus documentos hoy?"),
}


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
            return s[:3200] + (f"\n{SEP}\n" + MENSAJES[marca] if marca in MENSAJES else "")
    return AYUDA


def partir(resp: str, aviso: str = "") -> list[str]:
    """Separa la guía para Jesús del mensaje para reenviar: van en dos WhatsApp para que reenvíe el segundo tal cual."""
    guia, _, msj = resp.partition(SEP)
    guia, msj = guia.strip(), tachar(msj.strip())
    if not msj:
        return [guia + aviso]
    return [guia + "\n\n👇 Te mando el mensaje para que se lo reenvíes." + aviso, msj]


def responder(tel: str, texto: str) -> list[str]:
    """Devuelve 1 o 2 mensajes: la guía para Jesús y, aparte, el mensaje sugerido para el conductor."""
    texto = (texto or "").strip()
    if re.fullmatch(r"(?i)(ayuda|men[uú]|hola|\?|qu[eé] puedes hacer\??)", texto):
        return [AYUDA]
    limpio = tachar(texto)
    aviso = "\n\n🔒 No guardé la CURP ni el correo; pégalos tú en el grupo de DiDi Alianza." if limpio != texto else ""
    if CFG.mock_llm or not CFG.anthropic_api_key:
        return partir(sin_ia(limpio), aviso)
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
    return partir(resp, aviso)
