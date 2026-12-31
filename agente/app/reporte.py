"""Importa el Dashboard semanal de DiDi (Excel que manda Celia) a la base de datos.

Lee las hojas Productividad (nuevos) y Recuperación. La CURP se ignora y nunca se guarda.
Uso:  python -m app.reporte "Dashboard ___ Jesus W46 ___ TIJ.xlsx"
"""
import re
import sys
from datetime import date, datetime, timedelta

import openpyxl
from fastapi import HTTPException

from . import db
from .cuentas import lunes_de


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


DOCS = {"INE": "status ine", "Licencia": "status licencia", "Tarjeta de circulación": "status tarjeta de circ.",
        "Foto de perfil": "foto de perfil"}


def _es_num(x) -> bool:
    try:
        float(x)
        return True
    except (TypeError, ValueError):
        return False


def _promo(x) -> str:
    """Texto de la promoción de DiDi, sin las variables sin llenar ({{max}})."""
    t = str(_v(x) or "").strip()
    return "" if "{{" in t else t[:120]


def _filas(ws):
    hdr = None
    for fila in ws.iter_rows(values_only=True):
        celdas = [str(c).strip().lower() if c is not None else "" for c in fila]
        if hdr is None:
            if "id conductor" in celdas:
                hdr = celdas
                if "foto de perfil" in hdr:  # columna sin título con Approved / Rejected
                    i = hdr.index("foto de perfil") + 1
                    if i < len(hdr) and not hdr[i]:
                        hdr[i] = "_revision"
            continue
        if not any(_v(c) is not None for c in fila):
            continue
        yield dict(zip(hdr, fila))


PAGO = {"total_con_extra": "ganancias totales + bono extra", "total": "ganancias totales", "bono_nuevos": "recompensa de nuevos conductores",
        "por_ganancias": "% de ganancias como recompensas", "multiplicador": "multiplicador correspondiente",
        "bono_por_conductor": "bono por conductor adquirido"}


def _lunes_semana(semana: int | None, conductores: list[dict]) -> date | None:
    ultimos = [c["ultimo_viaje"] for c in conductores if c.get("ultimo_viaje")]
    ref = date.fromisoformat(max(ultimos)) if ultimos else date.today()
    if semana:
        # La semana ISO más cercana a los datos (el archivo puede llegar días después)
        candidatos = [date.fromisocalendar(a, semana, 1) for a in (ref.year - 1, ref.year, ref.year + 1)
                      if semana <= date(a, 12, 28).isocalendar()[1]]
        if candidatos:
            return min(candidatos, key=lambda d: abs((d - ref).days))
    return ref - timedelta(days=ref.weekday()) if ultimos else None


def leer(path: str, nombre_archivo: str = "") -> dict:
    m = re.search(r"W\s*(\d{1,2})\b", nombre_archivo or path, re.I)
    semana_archivo = int(m.group(1)) if m and 1 <= int(m.group(1)) <= 53 else None
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    hoja = lambda pref: next((wb[n] for n in wb.sheetnames if n.lower().startswith(pref.lower())), None)
    corte = None
    kpis: list[dict] = []
    pago: dict[str, float] = {}
    g = hoja("General")
    if g is not None:
        for fila in g.iter_rows(values_only=True):
            for i, c in enumerate(fila):
                if isinstance(c, str) and "data hasta" in c.lower() and i + 1 < len(fila):
                    corte = _fecha(fila[i + 1])
                elif isinstance(c, str) and "lunes de la semana" in c.lower() and i + 1 < len(fila) and not corte:
                    # «Cálculo Recompensa»: trae el lunes siguiente a la semana pagada (W50 → lunes 14 dic),
                    # que equivale a un «Data hasta» de esa semana cerrada
                    corte = _fecha(fila[i + 1])
            vals = [c for c in fila if c is not None and str(c).strip() != ""]
            if len(vals) >= 3 and isinstance(vals[0], str) and _es_num(vals[1]) and _es_num(vals[2]):
                kpis.append({"nombre": vals[0].strip(), "actual": _num(vals[1]), "meta": _num(vals[2]),
                             "cumplimiento": _num(vals[3]) if len(vals) > 3 else None})
            elif len(vals) == 2 and isinstance(vals[0], str) and "total cumplimiento" in vals[0].lower():
                kpis.append({"nombre": vals[0].strip(), "actual": _num(vals[1]), "meta": 1.0, "cumplimiento": _num(vals[1])})
            elif len(vals) == 2 and isinstance(vals[0], str) and _es_num(vals[1]):
                etiqueta = vals[0].strip().lower()
                for clave, texto in PAGO.items():  # «Ganancias Totales + Bono extra» va antes que «Ganancias Totales»
                    if etiqueta.startswith(texto):
                        pago[clave] = _num(vals[1])
                        break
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
                "ingreso": round(_num(r.get("ingreso por viajes")), 2),
                "promo": _promo(r.get("promoción activa") or r.get("recompensa activa")),
            })
    proceso = []
    ws = hoja("Conversi")
    if ws is not None:
        for r in _filas(ws):
            t = tel10(r.get("celular"))
            if t:
                docs = {k: str(_v(r.get(c)) or "") for k, c in DOCS.items()}
                proceso.append({"tel": t, "nombre": _nombre(r.get("nombre")), "estatus": str(_v(r.get("estatus")) or ""),
                                "rol": str(_v(r.get("rol")) or ""), "docs": docs,
                                "revision": str(_v(r.get("_revision")) or "")})
    if "total_con_extra" in pago:  # bono extra de DiDi (por ejemplo, el del programa de 12 semanas)
        semanal = pago.get("total", 0)
        pago["total"] = pago.pop("total_con_extra")
        pago["total_semanal"] = semanal
        pago["bono_extra"] = round(pago["total"] - semanal, 2)
    if not corte and "total" in pago:
        # El cálculo de recompensa es de una semana cerrada (lunes a domingo): se ubica por la semana del archivo
        # (W48 en el nombre) o, si no, por el último viaje que trae
        lun = _lunes_semana(semana_archivo, conductores)
        corte = (lun + timedelta(days=7)).isoformat() if lun else None
    sin_fecha = not corte
    return {"corte": corte or date.today().isoformat(), "conductores": conductores, "proceso": proceso, "kpis": kpis,
            "pago": pago if "total" in pago else None, "sin_fecha": sin_fecha}


def importar(path: str, nombre_archivo: str = "") -> dict:
    db.iniciar()
    datos = leer(path, nombre_archivo)
    if datos.get("sin_fecha"):
        # Sin «Data hasta» ni semana en el nombre no se sabe de qué semana es: guardarlo con la fecha de hoy
        # duplicaría viajes o pagos de otra semana si el archivo se sube días después.
        raise HTTPException(400, "No pude saber de qué semana es este reporte: no trae «Data hasta» ni la semana en el "
                                 "nombre. Renómbralo con la semana, por ejemplo «Reporte W51.xlsx», y vuelve a subirlo.")
    from . import bonos
    bonos.guardar_kpis(datos["corte"], datos.get("kpis", []), datos["conductores"])  # resumen de la semana para los bonos
    lun = lunes_de(datos["corte"])
    ini, fin = lun.isoformat(), (lun + timedelta(days=7)).isoformat()  # cortes de esa semana: martes a lunes siguiente
    with db.conexion() as con:
        mas_nuevo = con.execute("SELECT MAX(corte) AS c FROM viajes_semana").fetchone()["c"]
        reciente = not mas_nuevo or datos["corte"] >= mas_nuevo
        if not reciente:  # reporte de una semana pasada: solo completa sus viajes, no cambia estatus ni seguimiento
            for c in datos["conductores"]:
                con.execute("""INSERT OR IGNORE INTO conductores(tel,id_didi,nombre,origen,estatus,alta,ultimo_viaje,actualizado)
                               VALUES (?,?,?,?,?,?,?,?)""", (c["tel"], c["id_didi"], c["nombre"], c["origen"], c["estatus"],
                                                            c["alta"], c["ultimo_viaje"], datos["corte"]))
                con.execute("DELETE FROM viajes_semana WHERE tel=? AND corte>? AND corte<=?", (c["tel"], ini, fin))
                con.execute("INSERT INTO viajes_semana(tel, corte, viajes, horas) VALUES (?,?,?,?)",
                            (c["tel"], datos["corte"], c["viajes"], c["horas"]))
            datos["conductores"], datos["proceso"] = [], []
        for c in datos["conductores"]:
            con.execute(
                """INSERT INTO conductores(tel,id_didi,nombre,origen,estatus,alta,ultimo_viaje,actualizado)
                   VALUES (?,?,?,?,?,?,?,?)
                   ON CONFLICT(tel) DO UPDATE SET id_didi=excluded.id_didi, nombre=excluded.nombre, origen=excluded.origen,
                   estatus=excluded.estatus, alta=COALESCE(excluded.alta, conductores.alta),
                   ultimo_viaje=excluded.ultimo_viaje, actualizado=excluded.actualizado""",
                (c["tel"], c["id_didi"], c["nombre"], c["origen"], c["estatus"], c["alta"], c["ultimo_viaje"], datos["corte"]))
            # El reporte llega diario y acumula la semana (lunes a domingo): el más nuevo reemplaza al anterior
            con.execute("DELETE FROM viajes_semana WHERE tel=? AND corte>? AND corte<=?", (c["tel"], ini, fin))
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
    from . import presupuesto, seguimiento
    repetido = presupuesto.guardar_pago(ini, datos["pago"], nombre_archivo) if datos.get("pago") else None
    if reciente:
        seguimiento.guardar(datos)
    extra = {"pago": round(datos["pago"]["total"], 2), "semana_pago": ini} if datos.get("pago") else {}
    if repetido:
        extra = {"nota_pago": f"Este pago ya estaba guardado en la semana del {repetido}: no se volvió a sumar."}
    if not reciente:
        extra["nota"] = "Reporte de una semana pasada: se guardaron sus viajes" + (" y el pago" if extra else "")
    return {**extra, "corte": datos["corte"], "conductores": len(datos["conductores"]), "en_proceso": len(datos["proceso"]),
            "viajes": sum(c["viajes"] for c in datos["conductores"])}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python -m app.reporte archivo.xlsx")
        sys.exit(1)
    print(importar(sys.argv[1]))
