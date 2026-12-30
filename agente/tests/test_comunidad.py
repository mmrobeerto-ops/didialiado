"""Encuesta para choferes y mensajes con las métricas del grupo."""
import os

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from fastapi.testclient import TestClient  # noqa: E402

from app import comunidad, cuentas, db, seguimiento  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
H = {"x-admin-key": "clave-prueba"}


def limpiar():
    comunidad.iniciar(); cuentas.iniciar(); seguimiento.iniciar()
    with db.conexion() as con:
        for t in ("conductores", "viajes_semana", "podio_ocultos", "dia_meta", "dia_lista"):
            con.execute(f"DELETE FROM {t}")


def test_metricas_semana_mes_y_dia():
    limpiar()
    with db.conexion() as con:
        for tel, nom in (("6640000001", "Ana López"), ("6640000002", "Beto Ruiz"), ("6640000003", "Caro Díaz")):
            con.execute("INSERT INTO conductores(tel,nombre) VALUES (?,?)", (tel, nom))
        for tel, corte, v in (("6640000001", "2026-12-08", 50), ("6640000002", "2026-12-08", 30),
                              ("6640000001", "2026-12-15", 60), ("6640000002", "2026-12-15", 20), ("6640000003", "2026-12-15", 40),
                              ("6640000001", "2026-11-10", 10)):
            con.execute("INSERT INTO viajes_semana(tel,corte,viajes) VALUES (?,?,?)", (tel, corte, v))
        con.execute("INSERT INTO podio_ocultos(tel,desde) VALUES ('6640000003',0)")
    s = cli.get("/admin/grupo/metricas?periodo=semana", headers=H).json()
    assert s["viajes"] == 120 and s["viajes_ant"] == 80 and s["activos"] == 3 and s["subieron"] == 1
    assert [t["nombre"] for t in s["top"]] == ["Ana L.", "Beto R."]  # Caro se ocultó
    assert "+50% vs. anterior" in s["texto"] and "664" not in s["texto"] and "💬" in s["texto"]
    m = cli.get("/admin/grupo/metricas?periodo=mes", headers=H).json()
    assert m["viajes"] == 200 and m["viajes_ant"] == 10
    assert cli.get("/admin/grupo/metricas?periodo=dia", headers=H).json()["hay_datos"] is False
    with db.conexion() as con:
        for k, v in (("corte", "2026-12-18"), ("viajes", "75"), ("conductores", "4"), ("con_viajes", "3")):
            con.execute("INSERT INTO dia_meta VALUES (?,?)", (k, v))
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,viajes) VALUES ('6640000001','Ana López','activo',30)")
    d = cli.get("/admin/grupo/metricas?periodo=dia", headers=H).json()
    assert d["viajes"] == 75 and "3 de 4" in d["texto"] and "Ana L." in d["texto"]
    assert cli.get("/admin/grupo/metricas?periodo=año", headers=H).status_code == 400
