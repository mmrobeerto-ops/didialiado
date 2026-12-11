"""Validación de leads con el chatbot de DiDi: se guarda solo el resultado, nunca la CURP."""
import os

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from app import db, herramientas, validacion  # noqa: E402
from tests.test_control import H, cli, preparar  # noqa: E402


def limpiar():
    preparar()
    validacion.iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM validaciones")


def test_lee_la_respuesta_del_chatbot():
    r = validacion.leer_respuesta("Lead potencial, DiDi Express, exconductor con 415 días sin conexión")
    assert r == {"resultado": "potencial", "tipo": "exconductor", "dias_sin_conexion": 415, "producto": "DiDi Express"}
    assert validacion.leer_respuesta("Cliente potencial，Nuevo")["tipo"] == "nuevo"
    assert validacion.leer_respuesta("Not potential lead: BGC no aprobado") == {"resultado": "sin_potencial", "tipo": "bgc"}
    assert cli.post("/admin/validacion/leer", headers=H, json={"texto": "Cliente potencial, Nuevo"}).json()["tipo"] == "nuevo"


def test_guarda_resultado_sin_curp_y_saca_a_los_sin_potencial():
    limpiar()
    r = cli.post("/admin/conductor/6641000008/validacion", headers=H, json={
        "check_tipo": 4, "tipo": "exconductor", "dias_sin_conexion": 415, "producto": "DiDi Express", "placa": "abc-123d",
        "respuesta_bot": "check 4 GAXJ900101HBCLRS09 Lead potencial, exconductor con 415 días sin conexión"})
    assert r.status_code == 200
    f = cli.get("/admin/conductor/6641000008", headers=H).json()
    v = f["validaciones"][0]
    assert v["tipo_txt"] == "Exconductor / inactivo" and v["check_txt"] == "Número de CURP"
    assert "GAXJ900101HBCLRS09" not in v["respuesta_bot"] and "[CURP]" in v["respuesta_bot"]
    assert f["placa"] == "ABC123D"
    # Sin potencial: deja de recibir recordatorios y sale de la lista de llamadas
    cli.post("/admin/conductor/6641000009/validacion", headers=H, json={"check_tipo": 3, "tipo": "activo"})
    p = [x["tel"] for x in cli.get("/admin/control/prioridad", headers=H).json()["lista"]]
    assert "6641000009" not in p and "6641000008" in p
    assert cli.post("/admin/conductor/6641000009/validacion", headers=H, json={"tipo": "inventado"}).status_code == 400
    res = cli.get("/admin/validaciones", headers=H).json()
    assert res["personas"] == 2 and res["potenciales"] == 1


def test_zoe_guarda_la_placa():
    limpiar()
    herramientas.ejecutar("registrar_interesado", "6641000077",
                          {"nombre": "Lalo", "zona": "Tijuana", "tiene_auto": "Sí", "placa": "jez-000"})
    assert validacion.placa_de("6641000077") == "JEZ000"
