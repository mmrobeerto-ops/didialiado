"""Presupuesto (reparto 20/50/20/10) y avisos de avance con plantilla."""
import os

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from datetime import date  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import config, db, presupuesto, whatsapp  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
H = {"x-admin-key": "clave-prueba"}


class _Hoy(date):
    """El reporte de prueba es del 3 de diciembre de 2026: las cuentas de días se hacen con esa fecha."""
    @classmethod
    def today(cls):
        return cls(2026, 12, 3)


@pytest.fixture(autouse=True)
def _fecha_fija(monkeypatch):
    from app import herramientas
    monkeypatch.setattr(herramientas, "date", _Hoy)
    monkeypatch.setattr(presupuesto, "date", _Hoy)


def preparar():
    presupuesto.iniciar()
    with db.conexion() as con:
        for t in ("viajes_semana", "conductores", "pagos", "ajustes", "avances", "sin_avisos"):
            con.execute(f"DELETE FROM {t}")
        con.execute("INSERT INTO conductores(tel,nombre,alta) VALUES ('6642220001','LUIS SOTO', '2026-11-13')")
        con.execute("INSERT INTO viajes_semana(tel,corte,viajes,horas) VALUES ('6642220001','2026-12-02',50,8)")


def test_reparto_y_gastos():
    preparar()
    d = cli.post("/admin/presupuesto", headers=H, json={"semana": "2026-11-30", "pago": 10000,
                                                         "gastos": {"Renta de oficina": 4330, "Inventado": 99}}).json()
    assert [r["monto"] for r in d["reparto"]] == [2000, 5000, 2000, 1000]
    assert d["gasto_mes"] == 4330 + 3000 and "Inventado" not in d["gastos"]  # + página web (fijo)
    assert d["jesus_neto_semana"] == round(5000 - 7330 / 4.33)
    assert d["fondo_mes"] == round(10000 * 4.33 * 0.2)
    p = d["proyeccion"]
    assert p["premios"]["Puntos"] == 775  # 50 viajes en 2 días → 775 al mes
    assert p["premios"]["Bienvenida"] == 1  # a ese ritmo llega a 120 en sus primeros 30 días
    assert p["premios"]["Premio mayor"] == 1 and p["premio_mayor_monto"] == 3000  # 775 ≥ 750
    assert p["costo_mes"] == round(775 * 0.25 + 100 * 0.25 + 150 + 3000 + 400)  # puntos + constancia + Bienvenida + Premio Mayor + apartado anual

def test_avances_y_baja(monkeypatch):
    preparar()
    whatsapp.ENVIADOS.clear()
    object.__setattr__(config.CFG, "plantilla_avance", "avance_premio")
    try:
        assert presupuesto.enviar_avances()["enviados"] == 1
        assert presupuesto.enviar_avances()["enviados"] == 0  # una vez por semana
        v = [p["text"] for p in whatsapp.ENVIADOS[-1]["template"]["components"][0]["parameters"]]
        # Lleva 20 días con nosotros: el aviso le recuerda su Bienvenida (120 viajes en 30 días)
        assert v[0] == "Luis" and v[1] == "50 viajes desde tu alta" and v[2] == "70 viajes en 10 días"
        assert "Bienvenida" in v[3] and "lavado" in v[3]
        presupuesto.dar_de_baja("6642220001")
        assert presupuesto.enviar_avances(forzar_semana="2026-12-07")["enviados"] == 0
        assert presupuesto.es_baja(" baja ") and not presupuesto.es_baja("me di de baja ayer")
    finally:
        object.__setattr__(config.CFG, "plantilla_avance", "")


def test_semana_del_calculo_recompensa():
    from app.reporte import _lunes_semana
    from datetime import date
    assert _lunes_semana(48, [{"ultimo_viaje": "2026-11-29"}]) == date(2026, 11, 23)
    assert _lunes_semana(None, [{"ultimo_viaje": "2026-11-29"}]) == date(2026, 11, 23)
    assert _lunes_semana(1, [{"ultimo_viaje": "2027-01-06"}]) == date(2027, 1, 4)  # semana ISO 1 de 2027


def test_pago_guardado_y_fondo_estimado():
    preparar()
    presupuesto.guardar_pago("2026-11-23", {"total": 4024.2334, "por_ganancias": 3474.2334, "bono_nuevos": 550,
                                            "bono_por_conductor": 550, "multiplicador": 1})
    d = cli.get("/admin/presupuesto", headers=H).json()
    assert d["pago"] == 4024.23 and d["semana"] == "2026-11-23" and d["desglose"]["bono_nuevos"] == 550
    assert d["fondo_estimado"] and d["fondo_mes"] == round(4024.23 * 4.33 * 0.2)
    assert d["gastos"]["Página web y mantenimiento"] == 3000
    assert d["jesus_neto_semana"] == round(4024.23 * 0.5 - 3000 / 4.33)


def test_acumulado_desde_el_inicio_y_del_mes():
    from app.presupuesto import acumulado
    pagos = {"2026-11-23": 10000, "2026-11-30": 8000, "2026-12-07": 12000, "2026-12-14": 10000}
    a = acumulado(pagos, "2026-12")
    assert a["total"] == 40000 and a["semanas"] == 4 and a["desde"] == "2026-11-23"
    r = {x["clave"]: x["monto"] for x in a["reparto"]}
    assert r == {"premios": 8000, "jesus": 20000, "socio": 8000, "publicidad": 4000}
    # La semana del 30 de nov cuenta en diciembre (su jueves es 3 de dic)
    assert a["mes"]["semanas"] == 3 and a["mes"]["total"] == 30000
    assert [m["mes"] for m in a["por_mes"]] == ["2026-12", "2026-11"] and a["por_mes"][1]["partes"]["socio"] == 2000
    assert acumulado({}, "2026-12")["total"] == 0


def test_revision_detecta_repetidos_y_no_duplica_pago():
    from fastapi.testclient import TestClient
    from app import presupuesto as PR
    from app.main import app
    cli = TestClient(app)
    H = {"x-admin-key": "clave-prueba"}
    PR.iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM pagos")
        con.execute("DELETE FROM viajes_semana")
        for corte in ("2026-12-08", "2026-12-15"):  # mismo reporte en dos semanas
            for i, v in enumerate((40, 55, 61, 12)):
                con.execute("INSERT INTO viajes_semana(tel,corte,viajes,horas) VALUES (?,?,?,0)", (f"66477000{i}", corte, v))
        con.execute("INSERT INTO pagos(semana,pago,creado) VALUES ('2026-11-30', 5000, 0)")
        con.execute("INSERT INTO pagos(semana,pago,creado) VALUES ('2026-12-07', 5000, 0)")
    pago = {"total": 9100.5, "bono_nuevos": 1500, "por_ganancias": 7600.5, "multiplicador": 1.2}
    assert PR.guardar_pago("2026-12-14", pago, "W51.xlsx") is None
    assert PR.guardar_pago("2026-12-21", pago, "W51 copia.xlsx") == "2026-12-14"  # no se vuelve a sumar
    r = cli.get("/admin/presupuesto/revision", headers=H).json()
    assert [p["semana"] for p in r["pagos"]] == ["2026-11-30", "2026-12-07", "2026-12-14"]
    assert r["pagos"][0]["repetido_en"] == ["2026-12-07"] and r["pagos"][2]["archivo"] == "W51.xlsx"
    assert r["viajes_repetidos"][0]["semana"] == "2026-12-14" and len(r["avisos"]) == 2
    assert r["total_sin_repetidos"] == 14100.5
    r = cli.delete("/admin/presupuesto/pago/2026-12-07", headers=H).json()
    assert not r["pagos"][0]["repetido_en"]
    r = cli.delete("/admin/presupuesto/viajes/2026-12-14", headers=H).json()
    assert not r["viajes_repetidos"]
    with db.conexion() as con:
        assert con.execute("SELECT COUNT(*) n FROM viajes_semana").fetchone()["n"] == 4
    assert cli.get("/admin/presupuesto/revision").status_code == 401


def test_lee_bono_extra_y_reconteo(tmp_path):
    import openpyxl
    from app import reporte
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "General"
    for fila in (["Lunes de la semana", "2026-12-14"], ["% de ganancias como recompensas", 3000.5],
                 ["Recompensa de nuevos conductores", 0], ["Ganancias Totales", 3000.5],
                 ["Ganancias Totales + Bono extra ", 23000.5]):
        ws.append(fila)
    ruta = tmp_path / "Calculo Recompensa W50.xlsx"
    wb.save(ruta)
    p = reporte.leer(str(ruta), ruta.name)["pago"]
    assert p["total"] == 23000.5 and p["total_semanal"] == 3000.5 and p["bono_extra"] == 20000
    cli = TestClient(app)
    presupuesto.iniciar()
    with db.conexion() as con:
        con.execute("INSERT OR REPLACE INTO pagos(semana,pago,creado) VALUES ('2026-01-05', 999, 0)")
    r = cli.post("/admin/presupuesto/reconteo", headers={"x-admin-key": "clave-prueba"}).json()
    assert r["borrados"] >= 1 and r["pagos"] == []
    assert cli.post("/admin/presupuesto/reconteo").status_code == 401


def test_depositos_por_semana_con_desglose():
    from app.presupuesto import acumulado
    pagos = {"2026-12-07": 23386.24, "2026-12-14": 5684.46}
    des = {"2026-12-07": {"total": 23386.24, "por_ganancias": 3386.24, "bono_nuevos": 0, "bono_por_conductor": 550,
                          "multiplicador": 1, "bono_extra": 20000},
           "2026-12-14": {"total": 5684.46, "por_ganancias": 4034.46, "bono_nuevos": 1650, "bono_por_conductor": 550,
                          "multiplicador": 1}}
    d = acumulado(pagos, "2026-12", des)["depositos"]
    assert [x["semana"] for x in d] == ["2026-12-14", "2026-12-07"]
    assert d[0]["nuevos"] == 3 and d[1]["bono_extra"] == 20000 and d[1]["partes"]["jesus"] == 11693.12
    assert round(sum(x["partes"]["socio"] for x in d), 2) == round(29070.70 * 0.2, 2)
