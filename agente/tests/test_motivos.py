"""Respuestas y motivos (Gaxi y Jesús), tabla de premios con el avance de cada chofer y gráficas del comparativo."""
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
    assert dinamicas[:2] == ["Bienvenida", "Puntos"] and "Premio Mayor" in dinamicas and "Constancia" in dinamicas
    assert not any(d in dinamicas for d in ("Meta Plata", "Meta Oro", "Lealtad"))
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
    # Escribió hace 1 hora: Gaxi manda el texto tal cual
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


def test_plantillas_desde_el_panel(monkeypatch):
    from app import plantillas, recordatorios, whatsapp
    from app.config import CFG
    limpiar()
    with db.conexion() as con:
        con.execute("DELETE FROM ajustes WHERE clave='plantillas'")
    object.__setattr__(CFG, "plantilla_seguimiento", "")
    llamadas = []

    class Resp:
        def __init__(self, code, data):
            self.status_code, self._d, self.headers, self.text = code, data, {"content-type": "application/json"}, ""

        def json(self):
            return self._d
    estado = {"status": "PENDING"}
    object.__setattr__(CFG, "wa_token", "tok")
    try:
        monkeypatch.setattr(plantillas.httpx, "post", lambda url, **k: llamadas.append((url, k["json"])) or Resp(200, {"id": "1", "status": "PENDING"}))
        monkeypatch.setattr(plantillas.httpx, "get", lambda url, **k: Resp(200, {"data": [{"name": "recordatorio_registro_ze3", **estado}]}))
        # Sin WABA ID no se puede crear con Meta
        assert cli.post("/admin/plantillas/seguimiento/crear", headers=H).status_code == 400
        r = cli.post("/admin/plantillas/waba", headers=H, json={"waba_id": "1234567890"}).json()
        assert r["waba_id"] == "1234567890"
        r = cli.post("/admin/plantillas/seguimiento/crear", headers=H).json()
        assert "1234567890/message_templates" in llamadas[0][0] and llamadas[0][1]["language"] == "es_MX"
        assert "respóndeme NO" in llamadas[0][1]["components"][0]["text"]
        assert r["plantillas"][0]["status"] == "PENDING" and plantillas.activa("seguimiento") == ""
        # Meta la aprueba: Gaxi la usa sola, sin tocar el .env
        estado["status"] = "APPROVED"
        assert plantillas.estado("seguimiento", forzar=True)["status"] == "APPROVED"
        monkeypatch.setattr(whatsapp, "enviar_plantilla", lambda tel, nombre, v: llamadas.append(("enviar", nombre, v)) or True)
        r = cli.post("/admin/zoe/enviar", headers=H, json={"grupo": "listo", "mensajes": [{"tel": "6641000008", "texto": "x"}]}).json()
        assert r["enviados"] == 1 and r["resultados"][0]["via"] == "plantilla"
        assert llamadas[-1][1] == "recordatorio_registro_ze3"
        with db.conexion() as con:
            ult = con.execute("SELECT contenido FROM mensajes WHERE tel='6641000008' ORDER BY id DESC").fetchone()["contenido"]
        assert "Gaby" in ult and recordatorios.FRASE_SALIDA in ult  # si contesta NO, sale de la lista
    finally:
        object.__setattr__(CFG, "wa_token", "")
        with db.conexion() as con:
            con.execute("DELETE FROM ajustes WHERE clave='plantillas'")
