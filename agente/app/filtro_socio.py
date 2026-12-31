"""Filtro para rentar un auto de nuestros socios (prospectos SIN auto).

Requisitos que pidieron los socios:
- Licencia vigente con más de 2 años, de Tijuana.
- Carta de no antecedentes penales.
- $6,000 de entrada: renta y depósito.
- Aval; si no tiene, casa propia con comprobante de domicilio.
- Aceptar que vayamos a tomar foto de su domicilio y venir a la oficina en persona.
- Doping, si el socio lo pide.

Gaxi solo pregunta sí o no (nunca pide fotos de documentos por chat). Si cumple todo, Jesús recibe un aviso de
prioridad y la persona aparece en «Llamar primero». Gaxi sigue contestando hasta que Jesús toma la plática.
"""
import json
import time

from . import db, whatsapp
from .config import CFG

PREGUNTAS = {
    "licencia_2_anios": ("Licencia vigente de Tijuana con más de 2 años", {"si"}),
    "carta_antecedentes": ("Carta de no antecedentes penales", {"si", "puede_tramitar"}),
    "deposito_6000": ("$6,000 de entrada (renta y depósito)", {"si"}),
    "aval": ("Aval o casa propia con comprobante", {"aval", "casa_propia"}),
    "visita_domicilio": ("Foto de su domicilio y venir a la oficina", {"si"}),
    "doping": ("Doping si el socio lo pide", {"si"}),
}
TEXTO = {"si": "Sí", "no": "No", "no_sabe": "No sabe", "puede_tramitar": "La puede tramitar",
         "aval": "Tiene aval", "casa_propia": "Casa propia con comprobante", "ninguno": "Ni aval ni casa propia"}


def iniciar():
    with db.conexion() as con:
        cols = {f["name"] for f in con.execute("PRAGMA table_info(interesados)")}
        for c, t in (("filtro", "TEXT"), ("filtro_ok", "INTEGER"), ("aviso_auto", "REAL"), ("llamado", "REAL"),
                     ("llamado_nota", "TEXT"), ("mejor_hora", "TEXT")):
            if c not in cols:
                con.execute(f"ALTER TABLE interesados ADD COLUMN {c} {t}")


def resumen(respuestas: dict) -> str:
    return " · ".join(f"{PREGUNTAS[k][0]}: {TEXTO.get(v, v)}" for k, v in respuestas.items() if k in PREGUNTAS)


def evaluar(respuestas: dict) -> tuple[bool, list[str]]:
    faltan = [PREGUNTAS[k][0] for k, (_, ok) in PREGUNTAS.items() if respuestas.get(k) not in ok]
    return not faltan, faltan


def guardar(tel: str, respuestas: dict, notas: str = "") -> dict:
    iniciar()
    resp = {k: str(respuestas.get(k) or "no_sabe") for k in PREGUNTAS}
    cumple, faltan = evaluar(resp)
    ahora = time.time()
    with db.conexion() as con:
        i = con.execute("SELECT * FROM interesados WHERE tel=?", (tel,)).fetchone()
        if not i:
            con.execute("INSERT INTO interesados(tel,tiene_auto,creado,actualizado) VALUES (?,?,?,?)", (tel, "No", ahora, ahora))
            i = con.execute("SELECT * FROM interesados WHERE tel=?", (tel,)).fetchone()
        ya_avisado = bool(i["aviso_auto"])
        nota = " ".join((notas or "").split())[:200]
        con.execute("UPDATE interesados SET filtro=?, filtro_ok=?, tiene_auto=COALESCE(NULLIF(tiene_auto,''),'No'), "
                    "notas=TRIM(COALESCE(notas,'') || CASE WHEN ?='' OR INSTR(COALESCE(notas,''), ?)>0 THEN '' ELSE ' ' || ? END), "
                    "actualizado=? WHERE tel=?",
                    (json.dumps(resp, ensure_ascii=False), 1 if cumple else 0, nota, nota, nota, ahora, tel))
        if cumple and not ya_avisado:
            con.execute("UPDATE interesados SET aviso_auto=? WHERE tel=?", (ahora, tel))
        i = con.execute("SELECT * FROM interesados WHERE tel=?", (tel,)).fetchone()
    avisado = cumple and not ya_avisado and _avisar(i, resp)
    if cumple:
        return {"ok": True, "cumple": True, "avisado": avisado,
                "mensaje": "Cumple el filtro de los socios y Jesús ya fue avisado para llamarle primero. Dile que Jesús "
                           "le va a contactar para revisar sus papeles en persona y ver qué auto hay disponible. "
                           "Sigue contestando sus dudas mientras Jesús le escribe; no lo pases con pasar_con_asesor."}
    return {"ok": True, "cumple": False, "faltan": faltan,
            "mensaje": "Todavía no cumple todo lo que piden los socios. Dile con amabilidad qué le falta: "
                       + "; ".join(faltan) + ". Si lo consigue, que te avise y vuelves a usar filtro_socio. "
                       "Puedes ofrecerle anotarse en la lista de espera; Jesús lo ve en su panel."}


def _avisar(i, resp: dict) -> bool:
    if not CFG.asesor_tel:
        return False
    from .buscar import es_jesus
    if es_jesus(i["tel"]):
        return False
    datos = " · ".join(x for x in [i["nombre"] or "", i["zona"] or ""] if x)
    texto = "\n".join(["🔑 PRIORIDAD · Prospecto SIN AUTO que pasa el filtro de socios", f"Cel: {i['tel']}", datos,
                       resumen(resp), "", f"Llámale: tel:+{whatsapp.a_wa(i['tel'])}",
                       "Gaxi le sigue contestando hasta que tú le escribas.",
                       "Cuando le llames, márcalo en el panel → Resumen → Llamar primero."])
    from . import plantillas
    plantilla = plantillas.activa("aviso_cliente")
    if plantilla and whatsapp.enviar_plantilla(CFG.asesor_tel, plantilla,
                                               [i["tel"], f"🔑 PRIORIDAD: sin auto, pasó el filtro de socios · {datos}"[:500]]):
        return True
    return whatsapp.enviar_texto(CFG.asesor_tel, texto)
