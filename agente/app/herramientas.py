"""Herramientas que el agente puede usar. Cada una recibe el teléfono de quien escribe,
así un conductor solo puede consultar SU información."""
import time
from datetime import date, datetime

from . import db, whatsapp
from .config import CFG

# Metas mensuales por etapa (meses desde el alta con Aliado Zona Este)
METAS = {
    "Meses 1 a 3": [(300, "Meta Plata", "premio básico"), (600, "Meta Oro", "premio Oro"), (900, "Meta Élite", "premio Élite")],
    "Meses 4 a 6": [(600, "Meta Plata", "premio básico"), (900, "Meta Oro", "premio Oro")],
}

SCHEMAS = [
    {"name": "registrar_interesado",
     "description": "Guarda o actualiza a una persona interesada en manejar. Úsala cuando ya sepas su nombre, su zona y si tiene auto.",
     "input_schema": {"type": "object", "properties": {
         "nombre": {"type": "string", "description": "Nombre de la persona"},
         "zona": {"type": "string", "description": "Tijuana (colonia si la dijo), Tecate o Rosarito"},
         "tiene_auto": {"type": "string", "enum": ["Sí", "No", "No sabe"]},
         "notas": {"type": "string", "description": "Datos útiles: modelo del auto, si ya manejó en otra app, cuenta inactiva, horario preferido"}},
         "required": ["nombre", "zona", "tiene_auto"]}},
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
    {"name": "pasar_con_asesor",
     "description": "Avisa a Jesús para que continúe la conversación en persona y pausa las respuestas automáticas en este chat.",
     "input_schema": {"type": "object", "properties": {
         "motivo": {"type": "string", "description": "Resumen corto de por qué se pasa y qué necesita la persona"}},
         "required": ["motivo"]}},
]


def _meses_desde(alta: str | None) -> float | None:
    if not alta:
        return None
    try:
        d = datetime.strptime(alta, "%Y-%m-%d").date()
    except ValueError:
        return None
    return (date.today() - d).days / 30.44


def etapa(alta: str | None) -> str:
    m = _meses_desde(alta)
    if m is None:
        return "Sin fecha de alta"
    return "Meses 1 a 3" if m < 3 else "Meses 4 a 6" if m < 6 else "Mes 7 en adelante"


def registrar_interesado(tel: str, nombre: str, zona: str, tiene_auto: str, notas: str = "") -> dict:
    ahora = time.time()
    with db.conexion() as con:
        con.execute(
            """INSERT INTO interesados(tel,nombre,zona,tiene_auto,notas,creado,actualizado) VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(tel) DO UPDATE SET nombre=excluded.nombre, zona=excluded.zona, tiene_auto=excluded.tiene_auto,
               notas=TRIM(COALESCE(interesados.notas,'') || ' ' || excluded.notas), actualizado=excluded.actualizado""",
            (tel, nombre, zona, tiene_auto, notas, ahora, ahora))
    return {"ok": True, "mensaje": "Interesado guardado. Jesús lo verá en su panel."}


def consultar_mis_viajes(tel: str) -> dict:
    with db.conexion() as con:
        c = con.execute("SELECT * FROM conductores WHERE tel=?", (tel,)).fetchone()
        if not c:
            return {"encontrado": False,
                    "mensaje": "Este número no aparece en el último reporte de DiDi. Puede ser que esté registrado con otro número o que aún no haga su primer viaje."}
        hoy = date.today()
        mes = con.execute("SELECT COALESCE(SUM(viajes),0) v FROM viajes_semana WHERE tel=? AND strftime('%Y-%m', corte)=?",
                          (tel, hoy.strftime("%Y-%m"))).fetchone()["v"]
        ultima = con.execute("SELECT corte, viajes FROM viajes_semana WHERE tel=? ORDER BY corte DESC LIMIT 1", (tel,)).fetchone()
        tres = con.execute("SELECT COALESCE(SUM(viajes),0) v FROM viajes_semana WHERE tel=? AND corte >= date('now','-3 months')",
                           (tel,)).fetchone()["v"]
    et = etapa(c["alta"])
    res = {"encontrado": True, "nombre": c["nombre"].split(" ")[0], "etapa": et,
           "viajes_mes": mes, "viajes_ultima_semana": ultima["viajes"] if ultima else 0,
           "datos_al": ultima["corte"] if ultima else c["actualizado"],
           "nota": "Los viajes del mes suman los reportes semanales recibidos; pueden tener algunos días de atraso."}
    if et in METAS:
        siguiente = next((m for m in METAS[et] if m[0] > mes), None)
        logrado = next((m for m in reversed(METAS[et]) if m[0] <= mes), None)
        res["nivel_logrado"] = logrado[1] if logrado else None
        res["siguiente_meta"] = ({"nombre": siguiente[1], "viajes": siguiente[0], "faltan": siguiente[0] - mes, "premio": siguiente[2]}
                                 if siguiente else "Ya alcanzó la meta más alta de su etapa; puede ir por el Gran premio (1.er lugar, mínimo 900 viajes).")
    elif et == "Mes 7 en adelante":
        res["lealtad"] = {"viajes_ultimos_3_meses": tres, "meta": 2400, "faltan": max(0, 2400 - tres)}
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


def pasar_con_asesor(tel: str, motivo: str) -> dict:
    with db.conexion() as con:
        con.execute("INSERT INTO escalamientos(tel,motivo,creado) VALUES (?,?,?)", (tel, motivo, time.time()))
    db.pausar(tel, CFG.horas_pausa, motivo)
    if CFG.asesor_tel:
        # Aviso opcional al celular personal de Jesús. Fuera de la ventana de 24 h, Meta exige plantilla aprobada.
        whatsapp.enviar_texto(CFG.asesor_tel, f"🔔 Pasar con asesor\nCliente: {tel}\nMotivo: {motivo}")
    return {"ok": True, "mensaje": f"Jesús fue avisado. Las respuestas automáticas quedan en pausa {CFG.horas_pausa} h en este chat."}


FUNCIONES = {
    "registrar_interesado": registrar_interesado,
    "consultar_mis_viajes": consultar_mis_viajes,
    "liga_enviada": liga_enviada,
    "registro_llenado": registro_llenado,
    "agendar_induccion": agendar_induccion,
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
