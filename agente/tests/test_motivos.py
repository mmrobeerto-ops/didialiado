"""Respuestas y motivos (Zoe y Jesús), tabla de premios con el avance de cada chofer y gráficas del comparativo."""
import os

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from app import db, herramientas, motivos  # noqa: E402
from tests.test_control import H, cli, preparar  # noqa: E402


def limpiar():
    preparar()
    with db.conexion() as con:
        con.execute("DELETE FROM respuestas")


def test_jesus_anota_lo_que_le_respondieron():
    limpiar()
    r = cli.post("/admin/conductor/6641000009/respuesta", headers=H,
                 json={"motivo": "sin_auto", "interes": "pendiente", "texto": "Le chocaron el carro", "fuente": "llamada"})
    assert r.status_code == 200
    assert cli.post("/admin/conductor/6641000009/respuesta", headers=H,
                    json={"motivo": "inventado", "interes": "no"}).status_code == 400
    f = cli.get("/admin/conductor/6641000001", headers=H).json()
    assert f["respuestas"] == []
    # Lo va a pensar: sigue en la lista pero con menos prioridad y la razón dice por qué
    p = {x["tel"]: x for x in cli.get("/admin/control/prioridad", headers=H).json()["lista"]}
    assert "lo va a pensar" in p["6641000009"]["razon"]
    # Ya no le interesa: sale de la lista y de los recordatorios
    cli.post("/admin/conductor/6641000001/respuesta", headers=H,
             json={"motivo": "otra_app", "interes": "no", "texto": "Se fue a InDrive", "fuente": "whatsapp"})
    p = [x["tel"] for x in cli.get("/admin/control/prioridad", headers=H).json()["lista"]]
    assert "6641000001" not in p
    with db.conexion() as con:
        assert con.execute("SELECT 1 FROM no_recordar WHERE tel='6641000001'").fetchone()
    f = cli.get("/admin/conductor/6641000001", headers=H).json()
    assert f["respuestas"][0]["motivo_txt"] == "Se fue a otra app" and f["respuestas"][0]["fuente_txt"] == "WhatsApp de Jesús"


def test_resumen_cuenta_la_ultima_respuesta_de_cada_quien():
    limpiar()
    motivos.registrar("6641000001", "sin_motivo", "no", "No", "zoe")
    motivos.registrar("6641000001", "ganancia", "no", "No me sale con la gasolina", "zoe")
    motivos.registrar("6641000002", "otro_trabajo", "sigue", "Manejo en las tardes", "llamada")
    motivos.registrar("6641000003", "ganancia", "pendiente", "", "llamada")
    r = cli.get("/admin/respuestas", headers=H).json()
    assert r["personas"] == 3
    assert {m["clave"]: m["n"] for m in r["motivos"]} == {"ganancia": 2}  # los que siguen no cuentan como motivo
    assert r["intereses"] == {"sigue": 1, "pendiente": 1, "no": 1}
    assert len(r["lista"]) == 4 and r["lista"][0]["nombre"] == "Caro Gil"
    assert sum(s["no"] + s["sigue"] + s["pendiente"] for s in r["semanas"]) == 4
    assert cli.get("/admin/respuestas").status_code == 401


def test_zoe_registra_el_motivo():
    limpiar()
    assert any(s["name"] == "registrar_motivo" for s in herramientas.SCHEMAS)
    out = herramientas.ejecutar("registrar_motivo", "6641000005",
                                {"motivo": "seguridad", "interes": "no", "resumen": "Me asaltaron y ya no quiero"})
    assert out["ok"]
    r = motivos.de("6641000005")
    assert r[0]["fuente"] == "zoe" and r[0]["motivo"] == "seguridad"


def test_premios_y_avance_de_cada_chofer():
    limpiar()
    p = cli.get("/admin/premios", headers=H).json()
    dinamicas = [f["dinamica"] for f in p["tabla"]]
    assert dinamicas[:3] == ["Bienvenida", "Meta Plata", "Meta Oro"] and "Premio Mayor" in dinamicas
    assert all(0 <= c["pct"] <= 1 and c["faltan"] == max(0, c["meta"] - c["lleva"]) for c in p["choferes"])
    assert p["choferes"] == sorted(p["choferes"], key=lambda c: (-c["pct"], c["faltan"]))


def test_distribucion_de_viajes_por_chofer():
    limpiar()
    d = cli.get("/admin/control", headers=H).json()["comparativo"]["distribucion"]
    # Semana cerrada del 23 al 29 nov (corte 30 nov): 60, 70, 0, 40
    assert d["semana"] == "2026-11-23"
    assert {r["rango"]: r["n"] for r in d["rangos"]} == {"0": 1, "1-9": 0, "10-19": 0, "20-39": 0, "40-59": 1, "60+": 2}


def test_zoe_manda_el_recordatorio_desde_el_panel():
    import time

    from app import recordatorios, whatsapp
    from app.config import CFG
    limpiar()
    whatsapp.ENVIADOS.clear()
    # Escribió hace 1 hora: Zoe manda el texto tal cual
    db.guardar_mensaje("6641000009", "user", "Hola")
    r = cli.post("/admin/zoe/enviar", headers=H, json={"grupo": "listo", "mensajes": [
        {"tel": "6641000009", "texto": "Hola Fito 👋 ¿Qué día te conectas?"}]}).json()
    assert r["enviados"] == 1 and r["resultados"][0]["via"] == "texto"
    assert whatsapp.ENVIADOS[-1]["text"]["body"].startswith("Hola Fito")
    with db.conexion() as con:
        assert con.execute("SELECT grupo FROM contactos WHERE tel='6641000009'").fetchone()["grupo"] == "listo"
    # No ha escrito y no hay plantilla: no se manda y se explica por qué
    viejo = CFG.plantilla_seguimiento
    object.__setattr__(CFG, "plantilla_seguimiento", "")
    try:
        r = cli.post("/admin/zoe/enviar", headers=H, json={"mensajes": [{"tel": "6641000008", "texto": "Hola"}]}).json()
        assert r["enviados"] == 0 and "plantilla" in r["resultados"][0]["motivo"]
    finally:
        object.__setattr__(CFG, "plantilla_seguimiento", viejo)
    # Quien dijo que ya no le interesa no recibe nada
    recordatorios.no_recordar("6641000008")
    r = cli.post("/admin/zoe/enviar", headers=H, json={"mensajes": [{"tel": "6641000008", "texto": "Hola"}]}).json()
    assert r["enviados"] == 0
    assert recordatorios.lista(time.time())["grupos"]["listo"]["lista"][0]["ventana"] is True
