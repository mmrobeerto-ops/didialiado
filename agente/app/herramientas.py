"""Herramientas que el agente puede usar. Cada una recibe el teléfono de quien escribe,
así un conductor solo puede consultar SU información."""
import calendar
import time
from datetime import date, datetime, timedelta

from . import db, whatsapp
from .config import CFG

# ---------- Dinámicas por etapa (antigüedad desde el alta con Aliado Zona Este) ----------
# Catálogo que Gaxi puede decir a los choferes (sin costos internos).
PREMIOS = {
    "basico": "Premio Básico: lavado general, corte de pelo o recarga de celular de $150",
    "basico_plus": "Premio Básico Plus: soporte para celular, cargador o cables, kit de limpieza o cubrevolante",
    "oro": "Premio Oro: cambio de aceite mineral, tapetes de uso rudo o cámara de tablero",
    "intermedio": "Premio Intermedio: fundas de asientos, tapetes de uso rudo o vale de gasolina de $400",
    "cupon": "Cupón Aliado QR: lavado o servicio con descuento en un negocio aliado",
    "mayor": "Premio Mayor: hasta $3,000 en afinación completa, servicio mecánico mayor o detallado completo",
}
ETAPAS = {
    "e1": {"nombre": "Etapa 1 · Nuevos", "meses": "meses 1 a 3", "hasta_mes": 3},
    "e2": {"nombre": "Etapa 2 · Intermedios", "meses": "meses 4 y 5", "hasta_mes": 5},
    "e3": {"nombre": "Etapa 3 · Veteranos", "meses": "mes 6 en adelante", "hasta_mes": None},
}
# (viajes en el mes, nivel, premio, clave de costo en el presupuesto)
METAS = {
    "e1": [(350, "Meta Plata", "basico_plus", "Plata · Etapa 1"), (650, "Meta Oro", "oro", "Oro · Etapa 1")],
    "e2": [(400, "Meta Plata", "basico", "Plata · Etapa 2"), (750, "Meta Oro", "intermedio", "Oro · Etapa 2")],
}
BIENVENIDA_VIAJES, BIENVENIDA_DIAS = 120, 30
LEALTAD_MES, LEALTAD_MESES = 450, 3
PREMIO_MAYOR_MIN = 950
RECOMENDADO_VIAJES = 100


SCHEMAS = [
    {"name": "registrar_interesado",
     "description": "Guarda o actualiza a una persona interesada en manejar. Úsala cuando ya sepas su nombre, su zona y si tiene auto.",
     "input_schema": {"type": "object", "properties": {
         "nombre": {"type": "string", "description": "Nombre de la persona"},
         "zona": {"type": "string", "description": "Tijuana (colonia si la dijo), Tecate o Rosarito"},
         "tiene_auto": {"type": "string", "enum": ["Sí", "No", "No sabe"]},
         "notas": {"type": "string", "description": "Datos útiles: modelo del auto, si ya manejó en otra app, cuenta inactiva, horario preferido"},
         "placa": {"type": "string", "description": "Placa del auto, solo si la persona la dio (sirve para que Jesús valide su registro con DiDi)"}},
         "required": ["nombre", "zona", "tiene_auto"]}},
    {"name": "anotar_lista_espera",
     "description": "Anota a una persona SIN AUTO en la lista de espera para que Jesús le asigne un auto de nuestros socios. Úsala solo cuando ya tengas su nombre completo con apellidos, su CURP, su zona, qué transmisión maneja y si tiene licencia vigente. Si responde ok=false, pide solo el dato que falta.",
     "input_schema": {"type": "object", "properties": {
         "nombre_completo": {"type": "string", "description": "Nombre y apellidos, tal como los escribió"},
         "curp": {"type": "string", "description": "CURP de 18 caracteres, tal como la escribió"},
         "zona": {"type": "string", "description": "Tijuana con colonia, Tecate o Rosarito"},
         "transmision": {"type": "string", "enum": ["estandar", "automatico", "ambos"]},
         "licencia": {"type": "string", "enum": ["si", "no", "tramite"], "description": "Si tiene licencia de conducir vigente"},
         "notas": {"type": "string", "description": "Horario o días en que puede manejar, experiencia en apps, lo que pregunte del auto"}},
         "required": ["nombre_completo", "curp", "zona", "transmision", "licencia"]}},
    {"name": "consultar_mis_viajes",
     "description": "Consulta los viajes, la etapa y el avance hacia el siguiente premio de la persona que está escribiendo (según su número de WhatsApp). No recibe parámetros.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "liga_enviada",
     "description": "Anota que ya le mandaste a la persona la liga oficial de registro de DiDi.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "registro_llenado",
     "description": "Anota que la persona dice que ya llenó el formulario oficial de registro de DiDi.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "agendar_induccion",
     "description": "Aparta lugar en la próxima plática de Inducción Zona Este (grupos de 5, en la oficina).",
     "input_schema": {"type": "object", "properties": {
         "nombre": {"type": "string"},
         "preferencia": {"type": "string", "description": "Día u horario que prefiere, si lo dijo"}},
         "required": ["nombre"]}},
    {"name": "enviar_mi_pin",
     "description": "Manda por este chat un PIN nuevo para entrar a 'Mi cuenta' en didialiadotijuana.com, solo al número que está escribiendo y solo si es conductor del equipo. El PIN llega en un mensaje aparte; tú nunca lo ves. No recibe parámetros.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "registrar_motivo",
     "description": "Anota por qué una persona ya no quiere registrarse o dejó de manejar (o por qué maneja menos), para que el equipo lleve el control. Úsala en cuanto la persona dé un motivo o diga que ya no le interesa; una vez por motivo.",
     "input_schema": {"type": "object", "properties": {
         "motivo": {"type": "string", "enum": ["otro_trabajo", "ganancia", "otra_app", "sin_auto", "documentos", "seguridad",
                                              "personal", "fuera", "sin_motivo", "otro"],
                    "description": "otro_trabajo: consiguió trabajo o no tiene tiempo · ganancia: no le conviene lo que gana (tarifas, gasolina, comisión) · otra_app: se fue a Uber, InDrive u otra · sin_auto: no tiene auto o está en el taller · documentos: problemas con documentos o DiDi lo rechazó · seguridad: miedo o inseguridad · personal: salud o asunto familiar · fuera: se mudó o está fuera de la ciudad · sin_motivo: no le interesa y no dijo por qué · otro"},
         "interes": {"type": "string", "enum": ["sigue", "pendiente", "no"],
                     "description": "sigue: va a volver o seguir · pendiente: lo va a pensar o más adelante · no: ya no le interesa"},
         "resumen": {"type": "string", "description": "Lo que dijo, en una frase y con sus palabras"}},
         "required": ["motivo", "interes", "resumen"]}},
    {"name": "pasar_con_asesor",
     "description": "Avisa a Jesús para que continúe la conversación en persona y pausa las respuestas automáticas en este chat.",
     "input_schema": {"type": "object", "properties": {
         "motivo": {"type": "string", "description": "Resumen corto de por qué se pasa y qué necesita la persona"}},
         "required": ["motivo"]}},
]


def _fecha_alta(alta: str | None) -> date | None:
    try:
        return datetime.strptime((alta or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _mas_meses(d: date, n: int) -> date:
    a, m = divmod(d.month - 1 + n, 12)
    a, m = d.year + a, m + 1
    return date(a, m, min(d.day, calendar.monthrange(a, m)[1]))


def etapa(alta: str | None, hoy: date | None = None) -> str | None:
    """'e1' (meses 1 a 3), 'e2' (meses 4 y 5), 'e3' (mes 6 en adelante) o None sin fecha de alta."""
    d = _fecha_alta(alta)
    if not d:
        return None
    hoy = hoy or date.today()
    if hoy < _mas_meses(d, ETAPAS["e1"]["hasta_mes"]):
        return "e1"
    return "e2" if hoy < _mas_meses(d, ETAPAS["e2"]["hasta_mes"]) else "e3"


def cambio_de_etapa(alta: str | None, hoy: date | None = None) -> dict | None:
    """Fecha en que el chofer pasa a la siguiente etapa y qué metas tendrá (None si ya es veterano)."""
    d, et = _fecha_alta(alta), etapa(alta, hoy)
    if not d or et == "e3":
        return None
    sig = "e2" if et == "e1" else "e3"
    return {"fecha": _mas_meses(d, ETAPAS[et]["hasta_mes"]).isoformat(), "pasa_a": ETAPAS[sig]["nombre"],
            "dinamicas": dinamicas_de(sig)}


def dinamicas_de(et: str | None) -> list[str]:
    """Lo que un chofer puede ganar en su etapa, en frases cortas para Gaxi."""
    lista = []
    if et == "e1":
        lista.append(f"Bienvenida: {BIENVENIDA_VIAJES} viajes en tus primeros {BIENVENIDA_DIAS} días → {PREMIOS['basico']}")
    for viajes, nivel, premio, _ in METAS.get(et or "", []):
        lista.append(f"{nivel}: {viajes:,} viajes en el mes → {PREMIOS[premio]}")
    if et == "e3":
        lista.append(f"Lealtad: mínimo {LEALTAD_MES} viajes cada mes durante {LEALTAD_MESES} meses seguidos → {PREMIOS['cupon']}")
    lista.append(f"Premio Mayor del mes (todas las etapas): 1.er lugar con mínimo {PREMIO_MAYOR_MIN} viajes y la mejor tasa de "
                 f"aceptación → {PREMIOS['mayor']}")
    lista.append(f"Recomienda y gana: cupón de {PREMIOS['basico'].split(':')[0]} cuando tu recomendado complete "
                 f"{RECOMENDADO_VIAJES} viajes")
    return lista


def viajes_por_mes(con, tel: str) -> dict[str, int]:
    from .cuentas import mes_de_semana
    meses: dict[str, int] = {}
    for f in con.execute("SELECT corte, viajes FROM viajes_semana WHERE tel=?", (tel,)):
        k = mes_de_semana(f["corte"])
        meses[k] = meses.get(k, 0) + (f["viajes"] or 0)
    return meses


def bienvenida(con, tel: str, alta: str | None, hoy: date | None = None) -> dict | None:
    """Avance de la Bienvenida (120 viajes en los primeros 30 días). None si ya no aplica."""
    d = _fecha_alta(alta)
    hoy = hoy or date.today()
    if not d or (hoy - d).days > BIENVENIDA_DIAS + 7:  # 7 días de margen por el atraso del reporte
        return None
    fin = d + timedelta(days=BIENVENIDA_DIAS)
    v = 0
    for f in con.execute("SELECT corte, viajes FROM viajes_semana WHERE tel=?", (tel,)):
        corte = date.fromisoformat(f["corte"][:10])
        if corte >= d and corte - timedelta(days=6) < fin:  # semanas que tocan los primeros 30 días
            v += f["viajes"] or 0
    return {"viajes": v, "meta": BIENVENIDA_VIAJES, "faltan": max(0, BIENVENIDA_VIAJES - v),
            "vence": fin.isoformat(), "dias_restantes": max(0, (fin - hoy).days), "ganado": v >= BIENVENIDA_VIAJES,
            "premio": PREMIOS["basico"]}


def lealtad(meses: dict[str, int], hoy: date | None = None) -> dict:
    """Meses seguidos (antes del actual) con 450+ viajes y avance del mes en curso."""
    hoy = hoy or date.today()
    actual = hoy.strftime("%Y-%m")
    seguidos, d = 0, hoy.replace(day=1)
    while seguidos < LEALTAD_MESES - 1:
        d = (d - timedelta(days=1)).replace(day=1)
        if meses.get(d.strftime("%Y-%m"), 0) < LEALTAD_MES:
            break
        seguidos += 1
    v = meses.get(actual, 0)
    return {"meses_seguidos_cumplidos": seguidos, "mes_en_curso": seguidos + 1, "de": LEALTAD_MESES,
            "viajes_este_mes": v, "meta_mes": LEALTAD_MES, "faltan_este_mes": max(0, LEALTAD_MES - v),
            "premio": PREMIOS["cupon"]}


def registrar_interesado(tel: str, nombre: str, zona: str, tiene_auto: str, notas: str = "", placa: str = "") -> dict:
    ahora = time.time()
    with db.conexion() as con:
        con.execute(
            """INSERT INTO interesados(tel,nombre,zona,tiene_auto,notas,creado,actualizado) VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(tel) DO UPDATE SET nombre=excluded.nombre, zona=excluded.zona, tiene_auto=excluded.tiene_auto,
               notas=TRIM(COALESCE(interesados.notas,'') || ' ' || excluded.notas), actualizado=excluded.actualizado""",
            (tel, nombre, zona, tiene_auto, notas, ahora, ahora))
    placa = "".join(c for c in (placa or "").upper() if c.isalnum())[:10]
    if placa:
        from . import validacion
        validacion.iniciar()
        with db.conexion() as con:
            con.execute("UPDATE interesados SET placa=? WHERE tel=?", (placa, tel))
    return {"ok": True, "mensaje": "Interesado guardado. Jesús lo verá en su panel."}


def anotar_lista_espera(tel: str, nombre_completo: str, curp: str, zona: str, transmision: str, licencia: str = "si",
                        notas: str = "") -> dict:
    from . import espera
    r = espera.anotar(tel, nombre_completo, curp, zona, transmision, licencia, notas)
    if r.get("ok"):  # también queda como interesado sin auto, para el embudo y los recordatorios
        nota = f"Lista de espera de auto · {espera.TRANSMISION.get(transmision, transmision)}"
        registrar_interesado(tel, " ".join(nombre_completo.split()).title(), zona, "No", nota)
    return r


def consultar_mis_viajes(tel: str) -> dict:
    with db.conexion() as con:
        c = con.execute("SELECT * FROM conductores WHERE tel=?", (tel,)).fetchone()
        if not c:
            return {"encontrado": False,
                    "mensaje": "Este número no aparece en el último reporte de DiDi. Puede ser que esté registrado con otro número o que aún no haga su primer viaje."}
        hoy = date.today()
        meses = viajes_por_mes(con, tel)
        ultima = con.execute("SELECT corte, viajes FROM viajes_semana WHERE tel=? ORDER BY corte DESC LIMIT 1", (tel,)).fetchone()
        bien = bienvenida(con, tel, c["alta"], hoy)
    et = etapa(c["alta"], hoy)
    mes = meses.get(hoy.strftime("%Y-%m"), 0)
    res = {"encontrado": True, "nombre": c["nombre"].split(" ")[0],
           "etapa": f"{ETAPAS[et]['nombre']} ({ETAPAS[et]['meses']} con nosotros)" if et else "Sin fecha de alta",
           "alta_con_nosotros": c["alta"], "viajes_mes": mes, "viajes_ultima_semana": ultima["viajes"] if ultima else 0,
           "datos_al": ultima["corte"] if ultima else c["actualizado"],
           "lo_que_puede_ganar": dinamicas_de(et),
           "regla": "Cada mes se entrega solo el premio del nivel más alto alcanzado; los niveles no se suman.",
           "nota": "Los viajes del mes suman los reportes semanales recibidos; pueden tener algunos días de atraso."}
    if bien:
        res["bienvenida"] = bien
    if et in METAS:
        siguiente = next((m for m in METAS[et] if m[0] > mes), None)
        logrado = next((m for m in reversed(METAS[et]) if m[0] <= mes), None)
        res["nivel_logrado"] = f"{logrado[1]} ({PREMIOS[logrado[2]]})" if logrado else None
        res["siguiente_meta"] = ({"nombre": siguiente[1], "viajes": siguiente[0], "faltan": siguiente[0] - mes,
                                  "premio": PREMIOS[siguiente[2]]} if siguiente
                                 else f"Ya alcanzó la meta más alta de su etapa; puede ir por el Premio Mayor (1.er lugar, mínimo {PREMIO_MAYOR_MIN} viajes).")
    elif et == "e3":
        res["lealtad"] = lealtad(meses, hoy)
    res["premio_mayor"] = {"minimo": PREMIO_MAYOR_MIN, "faltan_para_el_minimo": max(0, PREMIO_MAYOR_MIN - mes)}
    cambio = cambio_de_etapa(c["alta"], hoy)
    if cambio and (date.fromisoformat(cambio["fecha"]) - hoy).days <= 31:
        res["cambio_de_etapa_pronto"] = cambio
    return res


def _marca(tel: str, campo: str, etapa: str) -> None:
    ahora = time.time()
    with db.conexion() as con:
        con.execute("INSERT OR IGNORE INTO interesados(tel, creado, actualizado) VALUES (?,?,?)", (tel, ahora, ahora))
        con.execute(f"UPDATE interesados SET {campo}=?, etapa=?, actualizado=? WHERE tel=?", (ahora, etapa, ahora, tel))


def liga_enviada(tel: str) -> dict:
    _marca(tel, "liga_enviada", "Liga enviada")
    return {"ok": True}


def registro_llenado(tel: str) -> dict:
    _marca(tel, "registro_llenado", "Dice que llenó el registro")
    return {"ok": True, "mensaje": "Anotado. Se confirmará cuando aparezca en el reporte de DiDi."}


def agendar_induccion(tel: str, nombre: str, preferencia: str = "") -> dict:
    with db.conexion() as con:
        con.execute("INSERT INTO induccion(tel,nombre,preferencia,creado) VALUES (?,?,?,?)", (tel, nombre, preferencia, time.time()))
    return {"ok": True, "mensaje": "Lugar solicitado. Jesús confirmará día y hora por este chat."}


PIN_MAX_DIA = 3


def enviar_mi_pin(tel: str) -> dict:
    """Crea un PIN nuevo y lo manda directo por WhatsApp. El PIN no regresa al modelo ni se guarda en el historial."""
    from . import cuentas  # import local para evitar ciclos
    tel = cuentas._tel(tel)
    ahora = time.time()
    with db.conexion() as con:
        if not con.execute("SELECT 1 FROM conductores WHERE tel=?", (tel,)).fetchone():
            return {"enviado": False,
                    "mensaje": "Este número no aparece en el reporte de DiDi del equipo. Puede estar registrado con otro número o aún no hace su primer viaje. Si cree que es un error, pásalo con Jesús."}
        con.execute("CREATE TABLE IF NOT EXISTS pin_envios (tel TEXT, creado REAL)")
        n = con.execute("SELECT COUNT(*) n FROM pin_envios WHERE tel=? AND creado>?", (tel, ahora - 86400)).fetchone()["n"]
        if n >= PIN_MAX_DIA:
            return {"enviado": False, "mensaje": "Ya se le mandaron 3 PIN hoy. Que use el último que recibió o que lo intente mañana."}
        con.execute("INSERT INTO pin_envios(tel, creado) VALUES (?,?)", (tel, ahora))
    pin = cuentas.nuevo_pin(tel)
    ok = whatsapp.enviar_texto(tel, f"🔐 Tu PIN para Mi cuenta es: *{pin}*\n\nEntra en didialiadotijuana.com → Mi cuenta, con tu celular y este PIN. No se lo compartas a nadie.")
    if not ok:
        return {"enviado": False, "mensaje": "No se pudo mandar el PIN. Pásalo con Jesús."}
    return {"enviado": True, "mensaje": "El PIN ya le llegó en un mensaje aparte. Los PIN anteriores dejaron de servir. No repitas ni inventes el PIN."}


def avisar_asesor(tel: str, motivo: str) -> bool:
    """Avisa al celular de Jesús. Un texto normal solo le llega si Jesús le escribió al número de Gaxi en las
    últimas 24 h (regla de Meta, y Meta lo rechaza después, no al enviarlo). Por eso, si hay plantilla aprobada,
    se usa siempre: llega a cualquier hora y dentro de las 24 h no se cobra."""
    from . import plantillas
    if plantilla := plantillas.activa("aviso_asesor"):
        # Las variables de plantilla no aceptan saltos de línea ni tabuladores
        limpio = " ".join(motivo.split())[:500] or "Sin motivo"
        if whatsapp.enviar_plantilla(CFG.asesor_tel, plantilla, [tel, limpio]):
            return True
    return whatsapp.enviar_texto(CFG.asesor_tel, f"🔔 Pasar con asesor\nCliente: {tel}\nMotivo: {motivo}")


def _ultimo_mensaje(tel: str) -> float | None:
    with db.conexion() as con:
        f = con.execute("SELECT MAX(ts) AS t FROM mensajes WHERE tel=?", (tel,)).fetchone()
    return f["t"] if f and f["t"] else None


def _quien_es(tel: str) -> str:
    with db.conexion() as con:
        c = con.execute("SELECT nombre FROM conductores WHERE tel=?", (tel,)).fetchone()
        if c:
            return f"Ya es conductor ({c['nombre'] or 'sin nombre'})"
        i = con.execute("SELECT nombre, etapa FROM interesados WHERE tel=?", (tel,)).fetchone()
    if i:
        return f"Ya estaba registrado como interesado ({i['nombre'] or 'sin nombre'}, {i['etapa'] or 'sin etapa'})"
    return "Cliente nuevo"


def avisar_nuevo_cliente(tel: str, nombre: str, texto: str, anuncio: str = "", en_pausa: bool = False) -> bool:
    """Avisa a Jesús de cada plática nueva: la primera vez que alguien escribe o cuando vuelve a escribir después
    de HORAS_NUEVA_PLATICA sin mensajes. Si el chat está en pausa (Jesús ya lo atiende), el aviso dice que la
    persona volvió a escribir y que Gaxi no le va a contestar. Se llama antes de guardar el mensaje de la persona."""
    if not (CFG.aviso_nuevo_cliente and CFG.asesor_tel):
        return False
    from .buscar import es_jesus
    if es_jesus(tel):
        return False
    t = _ultimo_mensaje(tel)
    if t and time.time() - t < CFG.horas_nueva_platica * 3600:
        return False
    quien = _quien_es(tel)
    dijo = " ".join((texto or "").split())[:200]
    origen = f"Anuncio: {anuncio}" if anuncio else "Escribió directo"
    detalle = " · ".join(x for x in ["Lo atiendes tú, Gaxi no le contesta" if en_pausa else "",
                                       nombre.strip() if nombre else "", quien, origen, f"Dijo: {dijo}"] if x)
    from . import plantillas
    plantilla = plantillas.activa("aviso_cliente")
    if plantilla and whatsapp.enviar_plantilla(CFG.asesor_tel, plantilla, [tel, detalle[:500]]):
        return True
    lineas = ["🟡 Te volvió a escribir un cliente que atiendes tú (Gaxi no le contesta)" if en_pausa
              else "🟢 Gaxi está atendiendo a un cliente", f"Cel: {tel}"]
    if nombre and nombre.strip():
        lineas.append(f"Nombre en WhatsApp: {nombre.strip()}")
    lineas += [quien, origen, f"Dijo: {dijo}", "",
               "Contéstale desde la app del 663 148 5878." if en_pausa else
               "Si quieres tomar la plática, contéstale desde la app del 663 148 5878 y Gaxi se hace a un lado."]
    return whatsapp.enviar_texto(CFG.asesor_tel, "\n".join(lineas))


def pasar_con_asesor(tel: str, motivo: str) -> dict:
    with db.conexion() as con:
        con.execute("INSERT INTO escalamientos(tel,motivo,creado) VALUES (?,?,?)", (tel, motivo, time.time()))
    db.pausar(tel, CFG.horas_pausa, motivo)
    if CFG.asesor_tel:
        avisar_asesor(tel, motivo)
    return {"ok": True, "mensaje": f"Jesús fue avisado. Las respuestas automáticas quedan en pausa {CFG.horas_pausa} h en este chat."}


def registrar_motivo(tel: str, motivo: str, interes: str, resumen: str = "") -> dict:
    from . import motivos
    motivos.registrar(tel, motivo, interes, resumen, "zoe")
    extra = " Ya no se le mandarán recordatorios." if interes == "no" else ""
    return {"ok": True, "mensaje": "Motivo anotado para el equipo." + extra}


FUNCIONES = {
    "registrar_interesado": registrar_interesado,
    "anotar_lista_espera": anotar_lista_espera,
    "consultar_mis_viajes": consultar_mis_viajes,
    "liga_enviada": liga_enviada,
    "registro_llenado": registro_llenado,
    "agendar_induccion": agendar_induccion,
    "enviar_mi_pin": enviar_mi_pin,
    "registrar_motivo": registrar_motivo,
    "pasar_con_asesor": pasar_con_asesor,
}


def ejecutar(nombre: str, tel: str, args: dict) -> dict:
    f = FUNCIONES.get(nombre)
    if not f:
        return {"error": f"Herramienta desconocida: {nombre}"}
    try:
        return f(tel, **(args or {}))
    except TypeError as e:
        return {"error": f"Parámetros inválidos: {e}"}
