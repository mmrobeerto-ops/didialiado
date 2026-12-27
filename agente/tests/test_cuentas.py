"""Perfil del conductor: PIN generado por el admin, sesión, viajes por semana/mes y avance del grupo."""
import os
import tempfile

os.environ.setdefault("MOCK_LLM", "1")
os.environ.setdefault("DB_PATH", "/tmp/prueba_zona_este.db")
os.environ.setdefault("FOTOS_DIR", tempfile.mkdtemp())
os.environ["ADMIN_KEY"] = "clave-prueba"

from fastapi.testclient import TestClient  # noqa: E402

from app import cuentas, db  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
ADM = {"x-admin-key": "clave-prueba"}


def preparar():
    cuentas._FALLOS.clear()
    with db.conexion() as con:
        for t in ("cuentas", "sesiones", "viajes_semana", "conductores", "equipo", "podio_ocultos"):
            con.execute(f"DELETE FROM {t}")
        for tel, nom in (("6641110001", "ANA MARIA LOPEZ"), ("6641110002", "BETO RUIZ"), ("6641110003", "CARLA DIAZ")):
            con.execute("INSERT INTO conductores(tel,nombre,origen,estatus,alta) VALUES (?,?,'Nuevo','Conductor activo','2026-10-01')", (tel, nom))
        for tel, corte, v in (("6641110001", "2026-11-24", 40), ("6641110001", "2026-12-01", 83), ("6641110001", "2026-12-08", 70),
                              ("6641110002", "2026-12-08", 120), ("6641110003", "2026-12-08", 0)):
            con.execute("INSERT INTO viajes_semana(tel,corte,viajes,horas) VALUES (?,?,?,10)", (tel, corte, v))


def entrar(tel, pin):
    return cli.post("/api/cuenta/entrar", json={"tel": tel, "pin": pin})


def test_pin_y_perfil_completo():
    preparar()
    assert cli.post("/admin/cuentas/6641110001/pin").status_code == 401
    pin = cli.post("/admin/cuentas/6641110001/pin", headers=ADM).json()["pin"]
    assert len(pin) == 6 and pin.isdigit()
    assert entrar("6641110001", "000000" if pin != "000000" else "111111").status_code == 401
    tok = entrar("+52 664 111 0001", pin).json()["token"]
    p = cli.get("/api/cuenta", headers={"Authorization": "Bearer " + tok}).json()
    assert p["corto"] == "Ana M." and p["semana"]["viajes"] == 70 and p["total"] == 193
    assert [s["viajes"] for s in p["semanas"]] == [40, 83, 70]
    meses = {m["mes"]: m["viajes"] for m in p["meses"]}
    assert meses == {"2026-11": 40, "2026-12": 153}
    g = p["grupo"]
    assert g["viajes"] == 190 and g["activos"] == 2 and g["conductores"] == 3 and g["lugar"] == 2
    assert g["ranking"] == [{"nombre": "Beto R.", "viajes": 120, "yo": False}, {"nombre": "Ana M.", "viajes": 70, "yo": True}]
    assert "6641110002" not in str(p)


def test_sin_sesion_y_salir():
    preparar()
    assert cli.get("/api/cuenta").status_code == 401
    pin = cli.post("/admin/cuentas/6641110002/pin", headers=ADM).json()["pin"]
    tok = entrar("6641110002", pin).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    assert cli.get("/api/cuenta", headers=h).status_code == 200
    cli.post("/api/cuenta/salir", headers=h)
    assert cli.get("/api/cuenta", headers=h).status_code == 401


def test_pin_nuevo_cierra_sesiones_y_bloqueo():
    preparar()
    pin = cli.post("/admin/cuentas/6641110002/pin", headers=ADM).json()["pin"]
    h = {"Authorization": "Bearer " + entrar("6641110002", pin).json()["token"]}
    cli.post("/admin/cuentas/6641110002/pin", headers=ADM)
    assert cli.get("/api/cuenta", headers=h).status_code == 401
    pin = cli.post("/admin/cuentas/6641110002/pin", headers=ADM).json()["pin"]
    malo = "123456" if pin != "123456" else "654321"
    for _ in range(5):
        assert entrar("6641110002", malo).status_code == 401
    assert entrar("6641110002", pin).status_code == 429


def test_faltantes_y_lista_admin():
    preparar()
    cli.post("/admin/cuentas/6641110001/pin", headers=ADM)
    nuevos = cli.post("/admin/cuentas/faltantes", headers=ADM).json()
    assert {n["tel"] for n in nuevos} == {"6641110002", "6641110003"}
    assert cli.post("/admin/cuentas/faltantes", headers=ADM).json() == []
    l = cli.get("/admin/cuentas", headers=ADM).json()
    assert l["corte"] == "2026-12-08" and l["conductores"][0]["tel"] == "6641110002"
    assert all(c["pin_creado"] for c in l["conductores"]) and "pin_hash" not in str(l)
    assert cli.post("/admin/cuentas/6649999999/pin", headers=ADM).status_code == 404


def test_mes_de_semana():
    # 'Data hasta' es el día siguiente al último con datos; la semana va de lunes a domingo
    assert cuentas.mes_de_semana("2026-11-30") == "2026-11"   # semana completa del 23 al 29 de nov
    assert cuentas.mes_de_semana("2026-12-01") == "2026-12"   # solo el lunes 30 de nov: semana del 30 nov al 6 dic
    assert cuentas.mes_de_semana("2026-12-02") == "2026-12"
    assert cuentas.mes_de_semana("2026-12-07") == "2026-12"   # semana completa del 30 nov al 6 dic


def test_podio_publico_y_ocultarse():
    preparar()
    with db.conexion() as con:
        con.execute("INSERT INTO conductores(tel,nombre) VALUES ('6641110004','DAVID SOLIS')")
        con.execute("INSERT INTO conductores(tel,nombre) VALUES ('6641110005','EVA PEREZ')")
        con.execute("INSERT INTO viajes_semana VALUES ('6641110004','2026-12-08',90,10)")
        con.execute("INSERT INTO viajes_semana VALUES ('6641110005','2026-12-08',60,10)")
    p = cli.get("/api/podio").json()
    assert p["corte"] == "2026-12-08"
    assert [(t["nombre"], t["viajes"]) for t in p["top"]] == [("Beto R.", 120), ("David S.", 90), ("Ana M.", 70)]
    assert "6641" not in str(p)
    # Beto se oculta desde Mi cuenta
    pin = cli.post("/admin/cuentas/6641110002/pin", headers=ADM).json()["pin"]
    h = {"Authorization": "Bearer " + entrar("6641110002", pin).json()["token"]}
    assert cli.get("/api/cuenta", headers=h).json()["podio_visible"] is True
    assert cli.post("/api/cuenta/podio", json={"visible": False}, headers=h).status_code == 200
    assert cli.get("/api/cuenta", headers=h).json()["podio_visible"] is False
    assert [t["nombre"] for t in cli.get("/api/podio").json()["top"]] == ["David S.", "Ana M.", "Eva P."]
    # el admin también puede ocultar / mostrar
    assert cli.post("/admin/cuentas/6641110004/podio/ocultar").status_code == 401
    cli.post("/admin/cuentas/6641110004/podio/ocultar", headers=ADM)
    assert [t["nombre"] for t in cli.get("/api/podio").json()["top"]] == ["Ana M.", "Eva P."]
    cli.post("/admin/cuentas/6641110002/podio/mostrar", headers=ADM)
    assert cli.get("/api/podio").json()["top"][0]["nombre"] == "Beto R."
    oc = {c["tel"]: c["podio_oculto"] for c in cli.get("/admin/cuentas", headers=ADM).json()["conductores"]}
    assert oc["6641110004"] == 1 and oc["6641110002"] == 0


def test_zoe_manda_pin_solo_al_que_escribe():
    import re
    from app import herramientas, whatsapp
    preparar()
    whatsapp.ENVIADOS.clear()
    with db.conexion() as con:
        con.execute("CREATE TABLE IF NOT EXISTS pin_envios (tel TEXT, creado REAL)")
        con.execute("DELETE FROM pin_envios")
    # No conductor: no se manda nada
    r = herramientas.ejecutar("enviar_mi_pin", "5216649990000", {})
    assert r["enviado"] is False and not whatsapp.ENVIADOS
    # Conductor: el PIN llega por WhatsApp y no regresa al modelo
    r = herramientas.ejecutar("enviar_mi_pin", "5216641110001", {})
    assert r["enviado"] is True and not re.search(r"\d{6}", str(r))
    msg = whatsapp.ENVIADOS[-1]
    assert msg["to"] == "526641110001"
    pin = re.search(r"\*(\d{6})\*", msg["text"]["body"]).group(1)
    assert cli.post("/api/cuenta/entrar", json={"tel": "6641110001", "pin": pin}).status_code == 200
    # Límite de 3 al día
    herramientas.ejecutar("enviar_mi_pin", "6641110001", {})
    herramientas.ejecutar("enviar_mi_pin", "6641110001", {})
    assert herramientas.ejecutar("enviar_mi_pin", "6641110001", {})["enviado"] is False


def test_carrera_del_mes_a_900():
    preparar()
    with db.conexion() as con:
        con.execute("INSERT INTO conductores(tel,nombre) VALUES ('6641110004','DAVID SOLIS')")
        con.execute("INSERT INTO viajes_semana VALUES ('6641110004','2026-12-01',500,40)")
        con.execute("INSERT INTO viajes_semana VALUES ('6641110004','2026-12-08',460,40)")
    c = cli.get("/api/carrera").json()
    assert c["mes"] == "2026-12" and c["meta"] == 900 and c["nombre_mes"] == "diciembre 2026"
    # Ana: 83 + 70 de diciembre (los 40 de noviembre no cuentan); Carla con 0 no entra
    assert [(t["nombre"], t["viajes"]) for t in c["top"]] == [("David S.", 960), ("Ana M.", 153), ("Beto R.", 120)]
    assert c["top"][0]["calificado"] and c["top"][0]["pct"] == 100 and c["top"][1]["faltan"] == 747 and c["top"][0]["primero"] and c["premio"] == 1000
    assert c["en_carrera"] == 3 and c["calificados"] == 1 and "6641" not in str(c)
    cli.post("/admin/cuentas/6641110004/podio/ocultar", headers=ADM)
    c = cli.get("/api/carrera").json()
    assert [t["nombre"] for t in c["top"]] == ["Ana M.", "Beto R."] and c["calificados"] == 1
