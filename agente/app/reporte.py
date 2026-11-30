"""Importa el Dashboard semanal de DiDi (Excel que manda Celia) a la base de datos.

Lee las hojas Productividad (nuevos) y Recuperación. La CURP se ignora y nunca se guarda.
Uso:  python -m app.reporte "Dashboard ___ Jesus W46 ___ TIJ.xlsx"
"""
import re
import sys
from datetime import date, datetime

import openpyxl

from . import db


def _v(x):
    return None if x in (None, "null", "") else x


def _num(x) -> float:
    try:
        return float(_v(x))
    except (TypeError, ValueError):
        return 0.0


def _fecha(x) -> str | None:
    x = _v(x)
    if x is None:
        return None
    if isinstance(x, (datetime, date)):
        return x.strftime("%Y-%m-%d")
    m = re.match(r"\d{4}-\d{2}-\d{2}", str(x))
    return m.group(0) if m else None


def tel10(x) -> str:
    d = re.sub(r"\D", "", str(_v(x) or ""))
    return d[-10:] if len(d) >= 10 else ""


def _nombre(x) -> str:
    return " ".join(p.capitalize() for p in str(_v(x) or "").split())


def _filas(ws):
    hdr = None
    for fila in ws.iter_rows(values_only=True):
        celdas = [str(c).strip().lower() if c is not None else "" for c in fila]
        if hdr is None:
            if "id conductor" in celdas:
                hdr = celdas
            continue
        if not any(_v(c) is not None for c in fila):
            continue
        yield dict(zip(hdr, fila))


def leer(path: str) -> dict:
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    hoja = lambda pref: next((wb[n] for n in wb.sheetnames if n.lower().startswith(pref.lower())), None)
    corte = None
    g = hoja("General")
    if g is not None:
        for fila in g.iter_rows(values_only=True):
            for i, c in enumerate(fila):
                if isinstance(c, str) and "data hasta" in c.lower() and i + 1 < len(fila):
                    corte = _fecha(fila[i + 1])
    conductores = []
    for nombre_hoja, origen in (("Productividad", "Nuevo"), ("Recuperaci", "Recuperado")):
        ws = hoja(nombre_hoja)
        if ws is None:
            continue
        for r in _filas(ws):
            estatus = str(_v(r.get("estatus conductor")) or _v(r.get("status del driver")) or "")
            if "otra ciudad" in estatus.lower():
                continue
            t = tel10(r.get("celular"))
            if not t:
                continue
            conductores.append({
                "tel": t, "id_didi": str(_v(r.get("id conductor")) or ""), "nombre": _nombre(r.get("nombre")),
                "origen": origen, "estatus": estatus,
                "alta": _fecha(r.get("fecha de regreso")) or _fecha(r.get("fecha del primer viaje")),
                "ultimo_viaje": _fecha(r.get("fecha de ultimo viaje")),
                "viajes": int(_num(r.get("viajes totales de la semana"))),
                "horas": round(_num(r.get("tiempo de conexión")), 2),
            })
    proceso = []
    ws = hoja("Conversi")
    if ws is not None:
        for r in _filas(ws):
            t = tel10(r.get("celular"))
            if t:
                proceso.append({"tel": t, "nombre": _nombre(r.get("nombre")), "estatus": str(_v(r.get("estatus")) or "")})
    return {"corte": corte or date.today().isoformat(), "conductores": conductores, "proceso": proceso}


def importar(path: str) -> dict:
    db.iniciar()
    datos = leer(path)
    with db.conexion() as con:
        for c in datos["conductores"]:
            con.execute(
                """INSERT INTO conductores(tel,id_didi,nombre,origen,estatus,alta,ultimo_viaje,actualizado)
                   VALUES (?,?,?,?,?,?,?,?)
                   ON CONFLICT(tel) DO UPDATE SET id_didi=excluded.id_didi, nombre=excluded.nombre, origen=excluded.origen,
                   estatus=excluded.estatus, alta=COALESCE(excluded.alta, conductores.alta),
                   ultimo_viaje=excluded.ultimo_viaje, actualizado=excluded.actualizado""",
                (c["tel"], c["id_didi"], c["nombre"], c["origen"], c["estatus"], c["alta"], c["ultimo_viaje"], datos["corte"]))
            # Un reporte por semana: si llega otro corte de la misma semana, reemplaza al anterior
            con.execute("DELETE FROM viajes_semana WHERE tel=? AND strftime('%Y-%W', corte)=strftime('%Y-%W', ?)",
                        (c["tel"], datos["corte"]))
            con.execute("INSERT INTO viajes_semana(tel, corte, viajes, horas) VALUES (?,?,?,?)",
                        (c["tel"], datos["corte"], c["viajes"], c["horas"]))
        # Cruza el registro oficial: quién ya aparece en DiDi como en proceso, listo o con primer viaje
        ahora = datetime.now().timestamp()
        for p in datos["proceso"]:
            con.execute("""INSERT INTO interesados(tel, nombre, origen, creado, actualizado) VALUES (?,?,'Reporte DiDi',?,?)
                           ON CONFLICT(tel) DO NOTHING""", (p["tel"], p["nombre"], ahora, ahora))
            con.execute("UPDATE interesados SET estatus_didi=?, etapa=?, actualizado=? WHERE tel=?",
                        (p["estatus"], "En DiDi: " + p["estatus"], ahora, p["tel"]))
        for c in datos["conductores"]:
            con.execute("UPDATE interesados SET estatus_didi=?, etapa='Conductor', actualizado=? WHERE tel=?", (c["estatus"], ahora, c["tel"]))
    return {"corte": datos["corte"], "conductores": len(datos["conductores"]), "en_proceso": len(datos["proceso"]),
            "viajes": sum(c["viajes"] for c in datos["conductores"])}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python -m app.reporte archivo.xlsx")
        sys.exit(1)
    print(importar(sys.argv[1]))
