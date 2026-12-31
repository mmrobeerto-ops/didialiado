"""Empezar de cero con pláticas y prospectos, sin tocar conductores ni bajas."""
import os

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
H = {"x-admin-key": "clave-prueba"}


def test_reinicio_borra_platicas_y_prospectos():
    db.iniciar()
    with db.conexion() as con:
        con.execute("INSERT OR REPLACE INTO interesados(tel,nombre,tiene_auto) VALUES ('6648800001','Ana','Sí')")
        con.execute("INSERT INTO mensajes(tel,rol,contenido,ts) VALUES ('6648800001','user','hola',1)")
        con.execute("INSERT OR REPLACE INTO conductores(tel,nombre) VALUES ('6648800002','Beto')")
    assert cli.post("/admin/reiniciar-prospectos", headers=H, json={"confirmar": "no"}).status_code == 400
    assert cli.post("/admin/reiniciar-prospectos", json={"confirmar": "BORRAR"}).status_code == 401
    r = cli.post("/admin/reiniciar-prospectos", headers=H, json={"confirmar": "borrar"}).json()
    assert r["ok"] and r["borrados"]["Prospectos (incluye «Llamar primero»)"] >= 1
    with db.conexion() as con:
        assert con.execute("SELECT COUNT(*) n FROM interesados").fetchone()["n"] == 0
        assert con.execute("SELECT COUNT(*) n FROM mensajes").fetchone()["n"] == 0
        assert con.execute("SELECT COUNT(*) n FROM conductores WHERE tel='6648800002'").fetchone()["n"] == 1
    assert cli.get("/admin/con-auto", headers=H).json()["total_pendientes"] == 0
