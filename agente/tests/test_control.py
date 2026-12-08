"""Centro de mando: notas, alertas semanales, meta del mes y a quién llamar primero."""
import os
import time

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from fastapi.testclient import TestClient  # noqa: E402

from app import agente, control, db, presupuesto  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
H = {"x-admin-key": "clave-prueba"}

# Semana pasada: 23 al 29 nov (corte 30 nov); esta semana: datos del lunes 30 nov al miércoles 2 dic (corte 3 dic)
ANT, ACT = "2026-11-30", "2026-12-03"


def preparar():
    control.iniciar()
    with db.conexion() as con:
        for t in ("conductores", "viajes_semana", "dia_lista", "contactos", "notas", "interesados", "no_recordar",
                  "mensajes", "pagos", "ajustes"):
            con.execute(f"DELETE FROM {t}")
        for tel, nombre, origen, alta in (("6641000001", "Ana Ruiz", "Nuevo", "2026-10-01"),
                                          ("6641000002", "Beto Paz", "Nuevo", "2026-10-01"),
                                          ("6641000003", "Caro Gil", "Nuevo", "2026-10-01"),
                                          ("6641000004", "Dani Sol", "Nuevo", "2026-12-01"),
                                          ("6641000005", "Eli Mar", "Nuevo", "2026-09-01")):
            con.execute("INSERT INTO conductores(tel,nombre,origen,estatus,alta) VALUES (?,?,?,?,?)",
                        (tel, nombre, origen, "Conductor activo", alta))
        semanas = {"6641000001": (60, 0),   # dejó de manejar
                   "6641000002": (70, 5),   # bajó mucho (esperaba 30 en 3 días)
                   "6641000003": (0, 12),   # volvió
                   "6641000004": (None, 8), # primer viaje esta semana
                   "6641000005": (40, 18)}  # va bien
        for tel, (antes, ahora) in semanas.items():
            if antes is not None:
                con.execute("INSERT INTO viajes_semana VALUES (?,?,?,?)", (tel, ANT, antes, 10))
            con.execute("INSERT INTO viajes_semana VALUES (?,?,?,?)", (tel, ACT, ahora, 5))
        con.execute("INSERT INTO viajes_semana VALUES ('6641000003','2026-11-23',30,8)")  # manejaba antes
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,detalle,viajes) VALUES ('6641000001','Ana Ruiz','sin_viajes','Último viaje: 29/11',0)")
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,detalle,viajes) VALUES ('6641000009','Fito','listo','Listo para conducir',0)")
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,detalle,viajes) VALUES ('6641000008','Gaby','registro','Falta subir: INE',0)")


def test_alertas_de_la_semana():
    preparar()
    with db.conexion() as con:
        a = control.alertas(con)
    tels = {k: [x["tel"] for x in a[k]] for k in ("dejo", "bajo", "volvio", "primero")}
    assert tels == {"dejo": ["6641000001"], "bajo": ["6641000002"], "volvio": ["6641000003"], "primero": ["6641000004"]}
    assert a["dias"] == 3


def test_meta_del_mes_y_proyeccion():
    preparar()
    r = cli.post("/admin/control/metas", json={"primeros": 5, "activos": 10, "viajes": 1000}, headers=H)
    assert r.status_code == 200
    av = {i["clave"]: i for i in r.json()["avance"]["indicadores"]}
    assert r.json()["avance"]["mes"] == "2026-12"
    assert av["viajes"]["actual"] == 43 and av["viajes"]["meta"] == 1000
    # Diciembre de DiDi: semanas del 30 nov al 3 ene (35 días); hay datos del 30 nov al 2 dic (3 días)
    assert r.json()["avance"]["dias_mes"] == 35 and r.json()["avance"]["dias_corridos"] == 3
    assert av["viajes"]["proyeccion"] == round(43 / 3 * 35)
    assert av["primeros"]["actual"] == 1 and av["activos"]["actual"] == 4
    assert cli.get("/admin/control").status_code == 401


def test_prioridad_por_dinero_en_juego():
    preparar()
    presupuesto.guardar_pago("2026-11-23", {"total": 1000, "por_ganancias": 400, "bono_nuevos": 550,
                                            "bono_por_conductor": 550, "multiplicador": 1})
    p = cli.get("/admin/control/prioridad", headers=H).json()
    assert p["valores"]["bono"] == 550
    orden = [x["tel"] for x in p["lista"]]
    # Ana hacía 60 viajes por semana (lo que se pierde en un mes) y Fito está listo para su primer viaje (bono)
    assert set(orden[:2]) == {"6641000001", "6641000009"}
    assert "Gaby" in [x["nombre"] for x in p["lista"]]
    # Si ya lo contactaste hoy, baja en la lista
    cli.post("/admin/dia/contacto/6641000009", headers=H)
    p = cli.get("/admin/control/prioridad", headers=H).json()
    fito = next(x for x in p["lista"] if x["tel"] == "6641000009")
    assert [x["tel"] for x in p["lista"]].index("6641000009") > 1 and "contactaste" in fito["razon"]
    ia = cli.post("/admin/control/ia", headers=H).json()
    assert ia["resumen"] and ia["lista"]


def test_notas_en_la_ficha_y_para_zoe():
    preparar()
    assert cli.post("/admin/conductor/6641000001/nota", json={"texto": "Carro en taller"}, headers=H).status_code == 200
    f = cli.get("/admin/conductor/6641000001", headers=H).json()
    assert f["notas"][0]["texto"] == "Carro en taller"
    assert [s["viajes"] for s in f["semanas"]] == [60, 0]
    assert f["grupo"] == "sin_viajes" and f["etapa"].startswith("Etapa")
    assert "Carro en taller" in agente._sistema("6641000001", "")
    cli.delete(f"/admin/conductor/nota/{f['notas'][0]['id']}", headers=H)
    assert cli.get("/admin/conductor/6641000001", headers=H).json()["notas"] == []
    assert cli.get("/admin/conductor/6649999999", headers=H).status_code == 404


def test_comparativo_semana_contra_semana():
    preparar()
    presupuesto.guardar_pago("2026-11-23", {"total": 900, "por_ganancias": 350, "bono_nuevos": 550,
                                            "bono_por_conductor": 550, "multiplicador": 1})
    c = cli.get("/admin/control", headers=H).json()["comparativo"]["semanas"]
    ant, act = c[-2], c[-1]
    assert ant["semana"] == "2026-11-23" and ant["pago"] == 900 and not ant["en_curso"]
    assert ant["viajes"] == 170 and ant["activos"] == 3 and ant["conductores"] == 4
    assert act["en_curso"] and act["dias"] == 3 and act["viajes"] == 43 and act["activos"] == 4
    assert act["nuevos"] == 1 and act["volvieron"] == 1 and act["dejaron"] == 1
