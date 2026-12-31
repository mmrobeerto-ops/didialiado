"""Herramientas que el agente puede usar. Cada una recibe el teléfono de quien escribe,
así un conductor solo puede consultar SU información."""
import calendar
import time
from datetime import date, datetime, timedelta

from . import db, whatsapp
from .config import CFG

# ---------- Premios 2027 (reglas en puntos.py) ----------
# Etapas: solo describen la antigüedad con nosotros; los premios ya no dependen de la etapa.
ETAPAS = {
    "e1": {"nombre": "Etapa 1 · Nuevos", "meses": "meses 1 a 3", "hasta_mes": 3},
    "e2": {"nombre": "Etapa 2 · Intermedios", "meses": "meses 4 y 5", "hasta_mes": 5},
    "e3": {"nombre": "Etapa 3 · Veteranos", "meses": "mes 6 en adelante", "hasta_mes": None},
}
BIENVENIDA_VIAJES, BIENVENIDA_DIAS = 120, 30
PREMIO_MAYOR_MIN = 750
RECOMENDADO_VIAJES, RECOMENDADO_DIAS = 50, 30  # el recomendado hace 50 viajes en su primer mes


SCHEMAS = [
    {"name": "registrar_interesado",
     "description": "Guarda o actualiza a una persona interesada en manejar. Úsala cuando ya sepas su nombre, su zona y si tiene auto.",
     "input_schema": {"type": "object", "properties": {
         "nombre": {"type": "string", "description": "Nombre de la persona"},
         "zona": {"type": "string", "description": "Tijuana (colonia si la dijo), Tecate o Rosarito"},
         "tiene_auto": {"type": "string", "enum": ["Sí", "No", "No sabe"]},
         "notas": {"type": "string", "description": "Datos útiles: modelo del auto, si ya manejó en otra app, cuenta inactiva, horario preferido"},
         "placa": {"type": "string", "description": "Placa del auto, solo si la persona la dio (sirve para que Jesús valide su registro con DiDi)"},
         "mejor_hora": {"type": "string", "description": "Si tiene auto: a qué hora prefiere que Jesús le llame (ej. 'hoy después de las 5', 'mañana en la mañana')"}},
         "required": ["nombre", "zona", "tiene_auto"]}},
    {"name": "registrar_socio",
     "description": "Úsala cuando un DUEÑO DE AUTOS quiere ser socio (rentar sus autos a nuestros choferes). Guarda sus datos y avisa a Jesús con prioridad; tú sigues contestando. Llámala en cuanto diga que tiene autos para rentar, aunque falten datos, y otra vez si te da más.",
     "input_schema": {"type": "object", "properties": {
         "nombre": {"type": "string"},
         "autos": {"type": "string", "description": "Cuántos autos tiene para rentar"},
         "modelos": {"type": "string", "description": "Modelos y años"},
         "renta_semanal": {"type": "string", "description": "Cuánto cobra de renta por semana"},
         "zona": {"type": "string"},
         "problema": {"type": "string", "description": "Lo que le preocupa o el problema que ha tenido con choferes"},
         "notas": {"type": "string"}}}},
    {"name": "filtro_socio",
     "description": "Guarda las respuestas del filtro para rentar un auto de nuestros socios (personas SIN auto). Úsala cuando ya te contestó las 6 preguntas. Si cumple, Jesús recibe un aviso de prioridad para llamarle; tú sigues contestando hasta que Jesús le escriba. Si no cumple, te dice qué le falta.",
     "input_schema": {"type": "object", "properties": {
         "licencia_2_anios": {"type": "string", "enum": ["si", "no", "no_sabe"], "description": "Licencia vigente de Tijuana con más de 2 años"},
         "carta_antecedentes": {"type": "string", "enum": ["si", "puede_tramitar", "no"], "description": "Carta de no antecedentes penales"},
         "deposito_6000": {"type": "string", "enum": ["si", "no", "no_sabe"], "description": "Puede dar $6,000 de entrada (renta y depósito)"},
         "aval": {"type": "string", "enum": ["aval", "casa_propia", "ninguno"], "description": "Tiene aval; si no, casa propia con comprobante de domicilio"},
         "visita_domicilio": {"type": "string", "enum": ["si", "no"], "description": "Acepta que vayamos a tomar foto de su domicilio y venir a la oficina en persona"},
         "doping": {"type": "string", "enum": ["si", "no"], "description": "Acepta hacerse un doping si el socio lo pide"},
         "notas": {"type": "string", "description": "Algo útil que haya dicho: cuándo podría juntar el depósito, si ya trabajó con autos rentados, etc."}},
         "required": ["licencia_2_anios", "carta_antecedentes", "deposito_6000", "aval", "visita_domicilio", "doping"]}},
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
     "description": "Consulta los viajes del mes, los puntos, lo que le alcanza, el siguiente premio, la constancia y la carrera a 750 de la persona que está escribiendo (según su número de WhatsApp). No recibe parámetros.",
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
    """Lo que un chofer puede ganar, en frases cortas para Gaxi (la Bienvenida solo aplica a los nuevos)."""
    from . import puntos as P
    lista = []
    if et == "e1":
        lista.append(f"Bienvenida: {BIENVENIDA_VIAJES} viajes en tus primeros {BIENVENIDA_DIAS} días → {P.REGALO}")
    lista.append(f"Puntos: 1 viaje = 1 punto (desde {P.EMPIEZA}). Se cambian por: "
                 + "; ".join(f"{p} {n:,} puntos" for n, p, _ in P.CATALOGO)
                 + f". No caducan mientras sigas activo (se pierden con {P.VENCEN_DIAS} días sin viajes).")
    lista.append(f"Constancia: {P.CONSTANCIA_PUNTOS} puntos extra al mes si haces mínimo {P.CONSTANCIA_VIAJES} viajes en cada semana del mes")
    lista.append(f"Premio Mayor del mes: el primero en llegar a {P.MAYOR_VIAJES} viajes gana ${P.monto_mayor(0):,} "
                 f"en {P.MAYOR_SERVICIOS}")
    lista.append(f"Premios finales del año: {P.ANUAL['viajes'][:1].lower() + P.ANUAL['viajes'][1:]} para quien haga más viajes en el año, y "
                 f"{P.ANUAL['semanas'][:1].lower() + P.ANUAL['semanas'][1:]} para quien más semanas se conecte haciendo mínimo {P.CONSTANCIA_VIAJES} viajes; "
                 f"{P.ANUAL_CONDICION}; {P.ANUAL_AVISO}")
    lista.append(f"Recomienda y gana: {P.REFERIDO.lower()} cuando tu recomendado haga {RECOMENDADO_VIAJES} viajes "
                 f"en sus primeros {RECOMENDADO_DIAS} días")
    lista.append(P.VENDER)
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
            "premio": "Bienvenida: lavado completo de regalo"}


def registrar_interesado(tel: str, nombre: str, zona: str, tiene_auto: str, notas: str = "", placa: str = "",
                         mejor_hora: str = "") -> dict:
    ahora = time.time()
    with db.conexion() as con:
        con.execute(
            """INSERT INTO interesados(tel,nombre,zona,tiene_auto,notas,creado,actualizado) VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(tel) DO UPDATE SET nombre=excluded.nombre, zona=excluded.zona, tiene_auto=excluded.tiene_auto,
               notas=CASE WHEN excluded.notas='' OR INSTR(COALESCE(interesados.notas,''), excluded.notas)>0
                          THEN interesados.notas ELSE TRIM(COALESCE(interesados.notas,'') || ' ' || excluded.notas) END,
               actualizado=excluded.actualizado""",
            (tel, nombre, zona, tiene_auto, notas, ahora, ahora))
    placa = "".join(c for c in (placa or "").upper() if c.isalnum())[:10]
    if placa:
        from . import validacion
        validacion.iniciar()
        with db.conexion() as con:
            con.execute("UPDATE interesados SET placa=? WHERE tel=?", (placa, tel))
    if tiene_auto == "Sí":
        from . import con_auto
        con_auto.iniciar()
        hora = " ".join((mejor_hora or "").split())[:80]
        if hora:
            with db.conexion() as con:
                con.execute("UPDATE interesados SET mejor_hora=? WHERE tel=?", (hora, tel))
        con_auto.avisar(tel)
        return {"ok": True, "mensaje": "Interesado con auto guardado y Jesús ya fue avisado para llamarle primero. "
                "Dile que Jesús le va a llamar en breve para ayudarle con su registro"
                + (" y que ya anotaste la hora que prefiere." if hora else " y pregúntale a qué hora le queda mejor la llamada; "
                   "si te la dice, vuelve a usar registrar_interesado con mejor_hora.")}
    return {"ok": True, "mensaje": "Interesado guardado. Jesús lo verá en su panel."}


def registrar_socio(tel, nombre="", notas="", **datos):
    from . import filtro_socio as F
    return F.registrar_dueno(tel, nombre, notas, **datos)


def filtro_socio(tel: str, notas: str = "", **respuestas) -> dict:
    from . import filtro_socio as F
    return F.guardar(tel, respuestas, notas)


def anotar_lista_espera(tel: str, nombre_completo: str, curp: str, zona: str, transmision: str, licencia: str = "si",
                        notas: str = "") -> dict:
    from . import espera
    r = espera.anotar(tel, nombre_completo, curp, zona, transmision, licencia, notas)
    if r.get("ok"):  # también queda como interesado sin auto, para el embudo y los recordatorios
        nota = f"Lista de espera de auto · {espera.TRANSMISION.get(transmision, transmision)}"
        registrar_interesado(tel, " ".join(nombre_completo.split()).title(), zona, "No", nota)
    return r


def consultar_mis_viajes(tel: str) -> dict:
    from . import puntos as P
    with db.conexion() as con:
        c = con.execute("SELECT * FROM conductores WHERE tel=?", (tel,)).fetchone()
        if not c:
            return {"encontrado": False,
                    "mensaje": "Este número no aparece en el último reporte de DiDi. Puede ser que esté registrado con otro número o que aún no haga su primer viaje."}
        hoy = date.today()
        meses = viajes_por_mes(con, tel)
        ultima = con.execute("SELECT corte, viajes FROM viajes_semana WHERE tel=? ORDER BY corte DESC LIMIT 1", (tel,)).fetchone()
        bien = bienvenida(con, tel, c["alta"], hoy)
        pts = P.estado(con, tel, hoy)
        mes_rep = hoy.strftime("%Y-%m")
        carrera = P.carrera_mayor(con, mes_rep)
        anual = P.lugar_anual(con, tel, mes_rep[:4])
    et = etapa(c["alta"], hoy)
    mes = meses.get(mes_rep, 0)
    res = {"encontrado": True, "nombre": c["nombre"].split(" ")[0],
           "etapa": f"{ETAPAS[et]['nombre']} ({ETAPAS[et]['meses']} con nosotros)" if et else "Sin fecha de alta",
           "alta_con_nosotros": c["alta"], "viajes_mes": mes, "viajes_ultima_semana": ultima["viajes"] if ultima else 0,
           "datos_al": ultima["corte"] if ultima else c["actualizado"],
           "puntos": {k: pts[k] for k in ("saldo", "alcanza_para", "siguiente", "vencidos", "empieza", "puntos_constancia")},
           "constancia_este_mes": pts["constancia_mes"],
           "premio_mayor": {"meta": P.MAYOR_VIAJES, "faltan": max(0, P.MAYOR_VIAJES - mes), "premio_hoy": carrera["monto"],
                            "ya_llego": tel in carrera["llegaron"], "va_primero": carrera["primero"] == tel,
                            "alguien_ya_llego": bool(carrera["llegaron"])},
           "lo_que_puede_ganar": dinamicas_de(et),
           "nota": "Los viajes suman los reportes semanales recibidos; pueden tener algunos días de atraso. "
                   "Para canjear puntos, Jesús registra el canje."}
    if bien:
        res["bienvenida"] = bien
    if anual:
        res["premios_del_anio"] = anual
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
    "filtro_socio": filtro_socio,
    "registrar_socio": registrar_socio,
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
