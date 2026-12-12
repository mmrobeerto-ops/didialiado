"""Bonos de la alianza (programa de 12 semanas): cumplimiento semanal, lo que falta y la tabla de bonos."""
import os

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from app import bonos, db  # noqa: E402
from tests.test_control import H, cli, preparar  # noqa: E402

# Los números de la hoja de DiDi (semana 11, datos hasta el 3 de diciembre)
KPIS = [{"nombre": "Nuevos conductores y conductores recuperados con primer viaje", "actual": 0, "meta": 8, "cumplimiento": 0.0},
        {"nombre": "Conductores con al menos 1 viaje esta semana (de lunes a domingo)", "actual": 0.61, "meta": 0.86, "cumplimiento": 0.708},
        {"nombre": "Viajes por conductor", "actual": 11.3, "meta": 39, "cumplimiento": 0.289},
        {"nombre": "Total cumplimiento semanal", "actual": 0.341, "meta": 1.0, "cumplimiento": 0.341}]


def limpiar():
    preparar()
    bonos.iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM bono_semanas")
        con.execute("DELETE FROM viajes_semana")
    choferes = [{"tel": str(i), "estatus": "Conductor activo", "viajes": 18 if i < 61 else 0} for i in range(100)]
    bonos.guardar_kpis("2026-12-03", KPIS, choferes)


def test_sin_configurar_pide_la_semana():
    limpiar()
    d = cli.get("/admin/bonos", headers=H).json()
    assert d["configurado"] is False and d["semana_datos"] == "2026-11-30"


def test_cumplimiento_y_lo_que_falta_esta_semana():
    limpiar()
    d = cli.post("/admin/bonos/inicio", headers=H, json={"semana_actual": 11}).json()
    assert d["inicio"] == "2026-09-21" and d["semana_actual"] == 11
    s11 = d["semanas"][10]
    assert s11["en_curso"] and s11["fuente"] == "didi" and abs(s11["total"] - 0.341) < 1e-9
    f = {i["clave"]: i for i in d["faltan"]["indicadores"]}
    assert f["dft"]["faltan"] == 8 and abs(f["dft"]["puntos_por_unidad"] - 0.05) < 1e-9
    assert f["pct"]["faltan"] == 25  # 86 de 100 choferes, llevan 61
    assert f["vpc"]["divisor"] == 97 and f["vpc"]["faltan"] == 2692  # (39 - 11.3) × 1,098 viajes ÷ 11.3
    assert d["faltan"]["dias_restantes"] == 4


def test_mes_3_con_semanas_capturadas_a_mano():
    limpiar()
    cli.post("/admin/bonos/inicio", headers=H, json={"semana_actual": 11})
    cli.post("/admin/bonos/semana/9", headers=H, json={"dft": 3, "c_pct": 0.809, "c_vpc": 1.256})
    d = cli.post("/admin/bonos/semana/10", headers=H, json={"dft": 5, "c_pct": 0.921, "c_vpc": 1.116}).json()
    m3 = d["bloques"][5]
    assert m3["actual"] and not m3["cerrado"]
    v = m3["valor"]
    assert abs(v["ret"] - (0.809 + 0.921 + 0.708) / 3) < 1e-9 and v["semanas_con_dato"] == 3
    assert m3["nivel"] == 1 and m3["pago"] == 20000  # 81% retención y 88% productividad: nivel 1
    # Para nivel 2 (90% y 90%) las semanas 11 y 12 tienen que promediar:
    n2 = m3["necesita_n2"]
    assert abs(n2["ret"] - (3.6 - 0.809 - 0.921) / 2) < 1e-9 and abs(n2["prod"] - (3.6 - 1.256 - 1.116) / 2) < 1e-9
    # Borrar lo capturado regresa al dato de DiDi (aquí no hay)
    d = cli.post("/admin/bonos/semana/9", headers=H, json={}).json()
    assert d["semanas"][8]["fuente"] is None


def test_mes_1_y_2_por_dft():
    limpiar()
    cli.post("/admin/bonos/inicio", headers=H, json={"semana_actual": 11})
    for n, dft in ((1, 4), (2, 5), (3, 2), (4, 8), (5, 6), (6, 6), (7, 6), (8, 4)):
        d = cli.post(f"/admin/bonos/semana/{n}", headers=H, json={"dft": dft, "c_pct": 0.8, "c_vpc": 0.5}).json()
    b = d["bloques"]
    assert [x["pago"] for x in b[:4]] == [5000, 5000, 0, 10000]
    assert b[4]["valor"] == 22 and b[4]["pago"] == 15000 and b[4]["faltan_n2"] == 10
    assert d["ganado"] == 35000 and d["maximo"] == 92500


def test_al_subir_el_reporte_se_guarda_la_semana():
    limpiar()
    with db.conexion() as con:
        n = con.execute("SELECT dft_meta, c_pct, conductores, con_viajes FROM bono_semanas WHERE lunes='2026-11-30'").fetchone()
    assert dict(n) == {"dft_meta": 8, "c_pct": 0.708, "conductores": 100, "con_viajes": 61}
    # Un reporte más viejo de la misma semana no pisa al más nuevo
    bonos.guardar_kpis("2026-12-02", [{"nombre": "Viajes por conductor", "actual": 5, "meta": 39, "cumplimiento": 0.1}], [])
    with db.conexion() as con:
        assert con.execute("SELECT corte FROM bono_semanas").fetchone()["corte"] == "2026-12-03"


def test_semana_sin_resumen_se_estima_con_los_viajes():
    limpiar()
    cli.post("/admin/bonos/inicio", headers=H, json={"semana_actual": 11})
    with db.conexion() as con:
        con.execute("DELETE FROM conductores")
        # Semana 12 (7 al 13 dic): reporte subido antes de la actualización, sin resumen guardado
        for tel, origen, alta, v in (("6640000001", "Nuevo", "2026-12-08", 5), ("6640000002", "Nuevo", "2026-10-01", 30),
                                     ("6640000003", "Recuperado", "2025-01-01", 12), ("6640000004", "Nuevo", "2026-10-01", 0)):
            con.execute("INSERT INTO conductores(tel,nombre,origen,estatus,alta) VALUES (?,?,?,?,?)", (tel, "X", origen, "Conductor activo", alta))
            con.execute("INSERT INTO viajes_semana VALUES (?,?,?,?)", (tel, "2026-12-11", v, 1))
        con.execute("INSERT INTO viajes_semana VALUES ('6640000003','2026-10-20',40,1)")  # manejaba antes y dejó
    d = cli.get("/admin/bonos", headers=H).json()
    s12 = d["semanas"][11]
    assert d["semana_actual"] == 12 and s12["en_curso"] and s12["fuente"] == "calculado"
    assert s12["dft"] == 2  # el nuevo de esta semana y el recuperado
    assert abs(s12["c_pct"] - 0.75 / 0.86) < 1e-9 and s12["vpc"] == 15.7
    assert d["faltan"]["indicadores"][0]["faltan"] == 6


def test_toma_el_ultimo_resumen_del_seguimiento():
    limpiar()
    with db.conexion() as con:
        con.execute("DELETE FROM bono_semanas")
        for k, v in (("corte", "2026-12-11"), ("conductores", "40"), ("con_viajes", "30"), ("viajes", "600")):
            con.execute("INSERT OR REPLACE INTO dia_meta VALUES (?,?)", (k, v))
        con.execute("DELETE FROM dia_kpis")
        for i, k in enumerate(KPIS):
            con.execute("INSERT INTO dia_kpis VALUES (?,?,?,?,?)", (i, k["nombre"], k["actual"], k["meta"], k["cumplimiento"]))
    cli.post("/admin/bonos/inicio", headers=H, json={"semana_actual": 12})
    d = cli.get("/admin/bonos", headers=H).json()
    assert d["semanas"][11]["fuente"] == "didi" and d["semanas"][11]["lunes"] == "2026-12-07"
