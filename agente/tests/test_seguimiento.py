"""Seguimiento del día: grupos a partir del reporte de DiDi."""
from app import seguimiento


def test_grupos_del_dia():
    datos = {"corte": "2026-12-03",  # datos de lunes a miércoles: 3 de 7 días
             "kpis": [{"nombre": "Viajes por conductor", "actual": 8, "meta": 35, "cumplimiento": 0.2}],
             "proceso": [
                 {"tel": "6640000001", "nombre": "Ana", "estatus": "Listo para conducir, sin viajes", "rol": "Con coche", "docs": {}, "revision": "Approved"},
                 {"tel": "6640000002", "nombre": "Beto", "estatus": "En proceso de registro", "rol": "", "docs": {"INE": "Sin subir documento", "Licencia": "Aprobado"}, "revision": ""},
                 {"tel": "6640000003", "nombre": "Caro", "estatus": "En proceso de registro", "rol": "", "docs": {"Tarjeta de circulación": "Rechazado"}, "revision": ""},
                 {"tel": "6640000004", "nombre": "Dani", "estatus": "Listo para conducir, sin viajes", "rol": "", "docs": {}, "revision": "Rejected"}],
             "conductores": [
                 {"tel": "6640000010", "nombre": "Eli", "estatus": "Conductor activo", "viajes": 0, "ingreso": 0, "ultimo_viaje": "2026-11-26", "promo": ""},
                 {"tel": "6640000011", "nombre": "Fer", "estatus": "Conductor activo", "viajes": 4, "ingreso": 300, "ultimo_viaje": "2026-12-02", "promo": ""},
                 {"tel": "6640000012", "nombre": "Gus", "estatus": "Conductor activo", "viajes": 30, "ingreso": 2000, "ultimo_viaje": "2026-12-02", "promo": ""},
                 {"tel": "6640000013", "nombre": "Hugo", "estatus": "Potencial comeback", "viajes": 0, "ingreso": 0, "ultimo_viaje": None, "promo": "Bono"},
                 {"tel": "6640000014", "nombre": "Ivan", "estatus": "No valido, ultimo viaje 2026-06-21", "viajes": 0, "ingreso": 0, "ultimo_viaje": None, "promo": ""},
                 {"tel": "6640000015", "nombre": "Juan", "estatus": "Conductor registrado en otra ciudad", "viajes": 0, "ingreso": 0, "ultimo_viaje": None, "promo": ""}]}
    g = {x["nombre"]: (x["grupo"], x["detalle"]) for x in seguimiento.armar(datos)}
    assert g["Ana"][0] == "listo"
    assert g["Beto"] == ("registro", "Falta subir: INE")
    assert g["Caro"] == ("rechazado", "Documento rechazado: Tarjeta de circulación")
    assert g["Dani"][0] == "rechazado"
    assert g["Eli"] == ("sin_viajes", "Último viaje: 26/11")
    assert g["Fer"][0] == "pocos"          # 3 días → se esperan 15 viajes; 4 es menos de la mitad
    assert g["Hugo"][0] == "recuperar"
    assert "Gus" not in g and "Ivan" not in g and "Juan" not in g
    assert [x["grupo"] for x in seguimiento.armar(datos)][0] == "listo"
