"""Prospectos con auto: aviso a Jesús y lista para llamar primero."""
import os

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from fastapi.testclient import TestClient  # noqa: E402

from app import con_auto, config, db, herramientas, plantillas, whatsapp  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
H = {"x-admin-key": "clave-prueba"}


def _textos():
    return [m.get("text", {}).get("body", "") or str(m.get("template", "")) for m in whatsapp.ENVIADOS]


def test_aviso_una_vez_y_lista(monkeypatch):
    con_auto.iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM interesados WHERE tel LIKE '66455%'")
        con.execute("DELETE FROM conductores WHERE tel LIKE '66455%'")
        con.execute("INSERT INTO conductores(tel,nombre) VALUES ('6645500009','Ya Maneja')")
    monkeypatch.setattr(plantillas, "activa", lambda clave: "")
    object.__setattr__(config.CFG, "asesor_tel", "6640000000")
    whatsapp.ENVIADOS.clear()
    try:
        r = herramientas.registrar_interesado("6645500001", "Ana Ruiz", "Tijuana, Mariano Matamoros", "Sí", "Versa 2018")
        assert "llamar" in r["mensaje"] and "mejor_hora" in r["mensaje"]
        assert len(whatsapp.ENVIADOS) == 1 and "PRIORIDAD" in _textos()[0] and "Versa 2018" in _textos()[0]
        # Vuelve a registrarse con la hora: no se repite el aviso, pero se guarda la hora
        r = herramientas.registrar_interesado("6645500001", "Ana Ruiz", "Tijuana", "Sí", mejor_hora="después de las 5")
        assert "ya anotaste" in r["mensaje"] and len(whatsapp.ENVIADOS) == 1
        # Sin auto o ya conductor: sin aviso
        herramientas.registrar_interesado("6645500002", "Beto", "Tijuana", "No")
        herramientas.registrar_interesado("6645500009", "Ya Maneja", "Tijuana", "Sí")
        assert len(whatsapp.ENVIADOS) == 1
    finally:
        object.__setattr__(config.CFG, "asesor_tel", "")
    d = cli.get("/admin/con-auto", headers=H).json()
    p = [x for x in d["pendientes"] if x["tel"].startswith("66455")]
    assert [x["tel"] for x in p] == ["6645500001"] and p[0]["mejor_hora"] == "después de las 5"
    d = cli.post("/admin/con-auto/6645500001/llamado", headers=H, json={"nota": "Viene el sábado"}).json()
    assert not [x for x in d["pendientes"] if x["tel"] == "6645500001"]
    assert [x for x in d["llamados"] if x["tel"] == "6645500001"][0]["llamado_nota"] == "Viene el sábado"
    d = cli.post("/admin/con-auto/6645500001/llamado", headers=H, json={"deshacer": True}).json()
    assert [x for x in d["pendientes"] if x["tel"] == "6645500001"]
    assert cli.get("/admin/con-auto").status_code == 401


def test_eliminar_y_notas_sin_repetir():
    herramientas.registrar_interesado("6645500021", "Mario", "Tijuana", "Sí", "Auto 2008 o más nuevo.")
    herramientas.registrar_interesado("6645500021", "Mario", "Tijuana", "Sí", "Auto 2008 o más nuevo.")
    herramientas.registrar_interesado("6645500021", "Mario", "Tijuana", "Sí", "Quiere cita.")
    with db.conexion() as con:
        assert con.execute("SELECT notas FROM interesados WHERE tel='6645500021'").fetchone()["notas"] == "Auto 2008 o más nuevo. Quiere cita."
    d = cli.delete("/admin/con-auto/6645500021", headers=H).json()
    assert not [x for x in d["pendientes"] + d["llamados"] if x["tel"] == "6645500021"]
    assert cli.delete("/admin/con-auto/6645500021").status_code == 401
