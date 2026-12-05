"""Recordatorios de registro: lista, toques, espera entre mensajes y salida con NO."""
import os
import time

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from fastapi.testclient import TestClient  # noqa: E402

from app import db, recordatorios, whatsapp  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
H = {"x-admin-key": "clave-prueba"}
DIA = 86400


def preparar():
    recordatorios.iniciar()
    with db.conexion() as con:
        for t in ("interesados", "conductores", "dia_lista", "contactos", "no_recordar", "mensajes", "pausas"):
            con.execute(f"DELETE FROM {t}")
        ahora = time.time()
        con.execute("""INSERT INTO interesados(tel,nombre,zona,tiene_auto,creado,actualizado,liga_enviada)
                       VALUES ('6645550001','Mario Paz','Tijuana','Sí',?,?,?)""", (ahora - 3 * DIA, ahora, ahora - 3 * DIA))
        # Ya está en DiDi: no debe salir como "sin empezar"
        con.execute("INSERT INTO interesados(tel,nombre,creado,actualizado) VALUES ('6645550002','Lalo',?,?)", (ahora, ahora))
        con.execute("INSERT INTO conductores(tel,nombre) VALUES ('6645550002','LALO')")
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,detalle,viajes) VALUES ('6645550003','ROSA DIAZ','registro','Falta subir: INE',0)")
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,detalle,viajes) VALUES ('6645550004','TONO','listo','Listo para conducir',0)")
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,detalle,viajes) VALUES ('6645550005','CHOFER','sin_viajes','',0)")


def grupos():
    r = cli.get("/admin/recordatorios", headers=H)
    assert r.status_code == 200
    return {g: {p["tel"]: p for p in v["lista"]} for g, v in r.json()["grupos"].items()}


def test_lista_por_grupo():
    preparar()
    g = grupos()
    assert set(g["sin_empezar"]) == {"6645550001"}  # Lalo ya aparece en DiDi
    assert g["sin_empezar"]["6645550001"]["detalle"] == "Tijuana · con auto · ya tiene la liga"
    assert set(g["registro"]) == {"6645550003"} and set(g["listo"]) == {"6645550004"}
    assert "6645550005" not in str(g)  # los que ya manejan no van aquí
    assert all(p["toca_hoy"] and p["toques"] == 0 for v in g.values() for p in v.values())
    assert cli.get("/admin/recordatorios").status_code == 401


def test_toques_y_espera():
    preparar()
    assert cli.post("/admin/recordatorios/6645550003/enviado?grupo=registro", headers=H).status_code == 200
    p = grupos()["registro"]["6645550003"]
    assert p["toques"] == 1 and not p["toca_hoy"]  # hay que esperar 2 días
    with db.conexion() as con:
        con.execute("UPDATE contactos SET creado=? WHERE tel='6645550003'", (time.time() - 3 * DIA,))
    assert grupos()["registro"]["6645550003"]["toca_hoy"]
    with db.conexion() as con:  # ya van 3: no se le vuelve a escribir
        for _ in range(2):
            con.execute("INSERT INTO contactos(tel,grupo,creado) VALUES ('6645550003','registro',?)", (time.time() - 3 * DIA,))
    p = grupos()["registro"]["6645550003"]
    assert p["toques"] == 3 and not p["toca_hoy"]


def test_respondio_despues_del_mensaje():
    preparar()
    cli.post("/admin/recordatorios/6645550004/enviado?grupo=listo", headers=H)
    assert not grupos()["listo"]["6645550004"]["respondio"]
    db.guardar_mensaje("6645550004", "user", "Hola, ¿cómo le hago?")
    assert grupos()["listo"]["6645550004"]["respondio"]


def test_no_despues_del_ultimo_recordatorio_lo_saca():
    preparar()
    whatsapp.ENVIADOS.clear()
    db.guardar_mensaje("6645550001", "assistant",
                       f"[Mensaje que Jesús le mandó] Si ya no te interesa, {recordatorios.FRASE_SALIDA} y no te vuelvo a escribir")
    assert not recordatorios.contesto_no("6645550001", "No sé cómo subir mi INE")
    assert recordatorios.contesto_no("6645550001", "No, gracias")
    wh = {"entry": [{"changes": [{"value": {"messages": [{"from": "5216645550001", "id": "rno1", "type": "text",
                                                          "text": {"body": "no"}}]}}]}]}
    cli.post("/webhook", json=wh)
    assert "6645550001" not in grupos()["sin_empezar"]
    assert "ya no te escribiremos" in whatsapp.ENVIADOS[-1]["text"]["body"]


def test_quitar_a_mano():
    preparar()
    cli.post("/admin/recordatorios/6645550004/quitar", headers=H)
    assert "6645550004" not in grupos()["listo"]
