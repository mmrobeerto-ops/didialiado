"""Presupuesto (reparto 20/50/20/10) y avisos de avance con plantilla."""
import os

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from fastapi.testclient import TestClient  # noqa: E402

from app import config, db, presupuesto, whatsapp  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
H = {"x-admin-key": "clave-prueba"}


def preparar():
    presupuesto.iniciar()
    with db.conexion() as con:
        for t in ("viajes_semana", "conductores", "pagos", "ajustes", "avances", "sin_avisos"):
            con.execute(f"DELETE FROM {t}")
        con.execute("INSERT INTO conductores(tel,nombre,alta) VALUES ('6642220001','LUIS SOTO', date('now','-20 days'))")
        con.execute("INSERT INTO viajes_semana(tel,corte,viajes,horas) VALUES ('6642220001','2026-12-02',50,8)")


def test_reparto_y_gastos():
    preparar()
    d = cli.post("/admin/presupuesto", headers=H, json={"semana": "2026-11-30", "pago": 10000,
                                                         "gastos": {"Renta de oficina": 4330, "Inventado": 99}}).json()
    assert [r["monto"] for r in d["reparto"]] == [2000, 5000, 2000, 1000]
    assert d["gasto_mes"] == 4330 and "Inventado" not in d["gastos"]
    assert d["jesus_neto_semana"] == 4000
    assert d["fondo_mes"] == round(10000 * 4.33 * 0.2)
    assert d["proyeccion"]["premios"]["Meta Oro"] == 1  # 50 viajes en 2 días → 775 al mes → Oro (600)

def test_avances_y_baja(monkeypatch):
    preparar()
    whatsapp.ENVIADOS.clear()
    object.__setattr__(config.CFG, "plantilla_avance", "avance_premio")
    try:
        assert presupuesto.enviar_avances()["enviados"] == 1
        assert presupuesto.enviar_avances()["enviados"] == 0  # una vez por semana
        v = [p["text"] for p in whatsapp.ENVIADOS[-1]["template"]["components"][0]["parameters"]]
        assert v[0] == "Luis" and v[1] == "50 viajes este mes"
        presupuesto.dar_de_baja("6642220001")
        assert presupuesto.enviar_avances(forzar_semana="2026-12-07")["enviados"] == 0
        assert presupuesto.es_baja(" baja ") and not presupuesto.es_baja("me di de baja ayer")
    finally:
        object.__setattr__(config.CFG, "plantilla_avance", "")
