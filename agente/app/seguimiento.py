"""Seguimiento del día: con cada reporte de DiDi arma la lista de a quién escribirle y los indicadores de la semana.

Grupos (en orden de prioridad para el bono de DiDi):
- listo:      ya puede manejar y no ha hecho su primer viaje (cuenta para la meta de "nuevos con primer viaje")
- rechazado:  DiDi rechazó su registro o un documento
- registro:   le faltan documentos
- sin_viajes: está en el equipo y no ha hecho viajes esta semana
- pocos:      maneja, pero va abajo del promedio que pide DiDi
- recuperar:  conductor antiguo que DiDi marca como "Potencial comeback"
"""
import time
from datetime import date

from fastapi import APIRouter, Header, HTTPException

from . import db
from .cuentas import lunes_de
from .equipo import _admin

router = APIRouter()

ESQUEMA = """
CREATE TABLE IF NOT EXISTS dia_meta (clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS dia_kpis (orden INTEGER, nombre TEXT, actual REAL, meta REAL, cumplimiento REAL);
CREATE TABLE IF NOT EXISTS dia_lista (tel TEXT, nombre TEXT, grupo TEXT, detalle TEXT, viajes INTEGER, ingreso REAL,
  ultimo_viaje TEXT, promo TEXT);
CREATE TABLE IF NOT EXISTS contactos (tel TEXT, grupo TEXT, creado REAL);
"""

GRUPOS = {
    "listo": "Listos sin primer viaje",
    "rechazado": "Rechazados por DiDi",
    "registro": "Registro incompleto",
    "sin_viajes": "Sin viajes esta semana",
    "pocos": "Pocos viajes esta semana",
    "recuperar": "Para recuperar",
}


def iniciar():
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def _dm(f: str) -> str:
    a, m, d = f[:10].split("-")
    return f"{int(d)}/{int(m)}"


def _meta_viajes(kpis: list[dict]) -> float:
    k = next((k for k in kpis if "viajes por conductor" in k["nombre"].lower()), None)
    return k["meta"] if k else 39.0


def armar(datos: dict) -> list[dict]:
    lista = []
    for p in datos["proceso"]:
        docs = p.get("docs", {})
        rechazados = [d for d, v in docs.items() if "rechaz" in v.lower()]
        faltan = [d for d, v in docs.items() if "sin subir" in v.lower()]
        rol = f" · {p['rol']}" if p.get("rol") else ""
        if p.get("revision", "").lower() == "rejected" or rechazados:
            det = ("Documento rechazado: " + ", ".join(rechazados)) if rechazados else "Registro rechazado por DiDi"
            grupo = "rechazado"
        elif "listo" in p["estatus"].lower():
            grupo, det = "listo", "Listo para conducir" + rol
        else:
            grupo, det = "registro", ("Falta subir: " + ", ".join(faltan)) if faltan else "Registro sin terminar" + rol
        lista.append({"tel": p["tel"], "nombre": p["nombre"], "grupo": grupo, "detalle": det,
                      "viajes": 0, "ingreso": 0, "ultimo_viaje": None, "promo": ""})
    meta = _meta_viajes(datos.get("kpis", []))
    # Días de la semana con datos (el reporte llega diario): la meta semanal se reparte
    dias = max(1, min(7, (date.fromisoformat(datos["corte"]) - lunes_de(datos["corte"])).days))
    esperado = meta * dias / 7
    for c in datos["conductores"]:
        st = c["estatus"].lower()
        if "otra ciudad" in st or "no valido" in st:
            continue
        if "potencial" in st:
            grupo, det = "recuperar", "Antiguo conductor de DiDi sin viajes"
        elif c["viajes"] == 0:
            grupo = "sin_viajes"
            det = f"Último viaje: {_dm(c['ultimo_viaje'])}" if c.get("ultimo_viaje") else "Sin viajes recientes"
        elif c["viajes"] < esperado / 2:
            grupo, det = "pocos", f"{c['viajes']} viajes · ${c.get('ingreso', 0):,.0f}"
        else:
            continue
        lista.append({"tel": c["tel"], "nombre": c["nombre"], "grupo": grupo, "detalle": det, "viajes": c["viajes"],
                      "ingreso": c.get("ingreso", 0), "ultimo_viaje": c.get("ultimo_viaje"), "promo": c.get("promo", "")})
    orden = list(GRUPOS)
    lista.sort(key=lambda x: (orden.index(x["grupo"]), x["viajes"], x["nombre"]))
    return lista


def guardar(datos: dict) -> None:
    iniciar()
    lista = armar(datos)
    activos = [c for c in datos["conductores"] if "otra ciudad" not in c["estatus"].lower()
               and "no valido" not in c["estatus"].lower() and "potencial" not in c["estatus"].lower()]
    with db.conexion() as con:
        con.execute("DELETE FROM dia_kpis")
        con.execute("DELETE FROM dia_lista")
        for i, k in enumerate(datos.get("kpis", [])):
            con.execute("INSERT INTO dia_kpis VALUES (?,?,?,?,?)", (i, k["nombre"], k["actual"], k["meta"], k["cumplimiento"]))
        for x in lista:
            con.execute("INSERT INTO dia_lista VALUES (?,?,?,?,?,?,?,?)",
                        (x["tel"], x["nombre"], x["grupo"], x["detalle"], x["viajes"], x["ingreso"], x["ultimo_viaje"], x["promo"]))
        for clave, valor in (("corte", datos["corte"]), ("subido", str(time.time())),
                             ("viajes", str(sum(c["viajes"] for c in activos))),
                             ("ingreso", str(round(sum(c.get("ingreso", 0) for c in activos), 2))),
                             ("conductores", str(len(activos))),
                             ("con_viajes", str(sum(1 for c in activos if c["viajes"] > 0)))):
            con.execute("INSERT OR REPLACE INTO dia_meta VALUES (?,?)", (clave, valor))


@router.get("/admin/dia")
def dia(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    iniciar()
    with db.conexion() as con:
        meta = {f["clave"]: f["valor"] for f in con.execute("SELECT * FROM dia_meta")}
        kpis = [dict(f) for f in con.execute("SELECT nombre, actual, meta, cumplimiento FROM dia_kpis ORDER BY orden")]
        filas = con.execute(
            """SELECT l.*, (SELECT MAX(creado) FROM contactos c WHERE c.tel=l.tel) AS contactado,
                      (SELECT 1 FROM pausas p WHERE p.tel=l.tel AND p.hasta>?) AS con_jesus
               FROM dia_lista l""", (time.time(),)).fetchall()
    grupos = {g: {"titulo": t, "lista": []} for g, t in GRUPOS.items()}
    for f in filas:
        grupos[f["grupo"]]["lista"].append(dict(f))
    return {"corte": meta.get("corte"), "resumen": {k: meta.get(k) for k in ("viajes", "ingreso", "conductores", "con_viajes")},
            "kpis": kpis, "grupos": grupos}


@router.post("/admin/dia/contacto/{tel}")
def contacto(tel: str, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    tel = "".join(c for c in tel if c.isdigit())[-10:]
    if len(tel) != 10:
        raise HTTPException(400, "Celular inválido")
    iniciar()
    with db.conexion() as con:
        g = con.execute("SELECT grupo FROM dia_lista WHERE tel=?", (tel,)).fetchone()
        con.execute("INSERT INTO contactos(tel, grupo, creado) VALUES (?,?,?)", (tel, g["grupo"] if g else "", time.time()))
    return {"ok": True}
