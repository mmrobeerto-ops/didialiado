"""Pruebas del flujo completo sin gastar API: MOCK_LLM=1 y sin token de WhatsApp (envíos simulados).
Correr:  MOCK_LLM=1 DB_PATH=/tmp/prueba.db pytest -q
Para probar con un reporte real:  REPORTE=ruta/al/archivo.xlsx  (no se sube a ningún lado)
"""
import os
import sqlite3

os.environ.setdefault("MOCK_LLM", "1")
os.environ.setdefault("DB_PATH", "/tmp/prueba_zona_este.db")
os.environ["WA_TOKEN"] = ""
os.environ["ADMIN_KEY"] = "clave-prueba"
if os.path.exists(os.environ["DB_PATH"]):
    os.remove(os.environ["DB_PATH"])

from fastapi.testclient import TestClient  # noqa: E402

from app import db, herramientas, whatsapp  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)


def webhook(tel, texto, wa_id):
    return {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp", "contacts": [{"wa_id": "521" + tel, "profile": {"name": "Prueba"}}],
        "messages": [{"from": "521" + tel, "id": wa_id, "type": "text", "text": {"body": texto}}]}}]}]}


def ultimo():
    return whatsapp.ENVIADOS[-1]["text"]["body"]


def test_verificacion_webhook():
    r = cli.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "cambia-esto", "hub.challenge": "123"})
    assert r.status_code == 200 and r.text == "123"
    assert cli.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "mal", "hub.challenge": "1"}).status_code == 403


def test_saludo_y_registro_de_interesado():
    cli.post("/webhook", json=webhook("6640000001", "Hola", "m1"))
    assert "Gaxi" in ultimo()
    cli.post("/webhook", json=webhook("6640000001", "soy Juan, tengo auto 2015", "m2"))
    assert "Juan" in ultimo()
    with db.conexion() as con:
        assert con.execute("SELECT nombre FROM interesados WHERE tel='6640000001'").fetchone()["nombre"] == "Juan"


def test_no_contesta_dos_veces_el_mismo_mensaje():
    n = len(whatsapp.ENVIADOS)
    cli.post("/webhook", json=webhook("6640000001", "Hola", "m1"))
    assert len(whatsapp.ENVIADOS) == n


def test_pasar_con_asesor_pausa_el_chat():
    cli.post("/webhook", json=webhook("6640000002", "quiero hablar con una persona", "m3"))
    assert "Jesús" in ultimo()
    n = len(whatsapp.ENVIADOS)
    cli.post("/webhook", json=webhook("6640000002", "¿sigues ahí?", "m4"))
    assert len(whatsapp.ENVIADOS) == n  # en pausa: no contesta el bot
    assert cli.post("/admin/reanudar/6640000002", headers={"x-admin-key": "clave-prueba"}).status_code == 200
    assert not db.en_pausa("6640000002")


def test_eco_de_jesus_pausa_el_bot():
    eco = {"entry": [{"changes": [{"field": "smb_message_echoes", "value": {"message_echoes": [{"to": "5216640000003", "text": {"body": "Hola, soy Jesús"}}]}}]}]}
    cli.post("/webhook", json=eco)
    assert db.en_pausa("6640000003")


def test_consulta_de_viajes_con_datos_de_prueba():
    with db.conexion() as con:
        con.execute("INSERT OR REPLACE INTO conductores(tel,nombre,origen,estatus,alta,actualizado) VALUES ('6640000004','Brandon Rios','Nuevo','Conductor activo',date('now','-20 days'),date('now'))")
        con.execute("INSERT OR REPLACE INTO viajes_semana VALUES ('6640000004', date('now','start of month','+6 days'), 140, 30)")
    d = herramientas.consultar_mis_viajes("6640000004")
    assert d["etapa"].startswith("Etapa 1 · Nuevos") and d["viajes_mes"] == 140
    assert d["bienvenida"]["ganado"]  # 140 viajes en sus primeros 30 días (meta 120)
    assert d["puntos"]["siguiente"]["premio"] == "Lavado completo" and d["premio_mayor"]["faltan"] == 760
    cli.post("/webhook", json=webhook("6640000004", "¿cuántos viajes llevo?", "m5"))
    assert "140" in ultimo() and "puntos" in ultimo() and "lavado completo" in ultimo()


def test_otro_numero_no_ve_datos_ajenos():
    d = herramientas.consultar_mis_viajes("6649999999")
    assert d["encontrado"] is False


def test_admin_protegido():
    assert cli.get("/admin/interesados").status_code == 401
    assert cli.get("/admin/interesados", headers={"x-admin-key": "clave-prueba"}).status_code == 200


def test_importar_reporte_real_si_existe():
    ruta = os.environ.get("REPORTE")
    if not ruta or not os.path.exists(ruta):
        return
    from app import reporte
    res = reporte.importar(ruta)
    assert res["conductores"] > 0
    with sqlite3.connect(os.environ["DB_PATH"]) as con:
        columnas = [c[1] for c in con.execute("PRAGMA table_info(conductores)")]
    assert "curp" not in columnas  # la CURP nunca se guarda


def test_seguimiento_de_liga_y_cruce_con_reporte():
    import time as _t
    herramientas.liga_enviada("6640000005")
    with db.conexion() as con:
        con.execute("UPDATE interesados SET liga_enviada=?, nombre='Rosa' WHERE tel='6640000005'", (_t.time() - 2 * 86400,))
    h = {"x-admin-key": "clave-prueba"}
    pend = cli.get("/admin/seguimiento", headers=h).json()
    assert any(p["tel"] == "6640000005" for p in pend)
    # al aparecer en el reporte de DiDi, sale del seguimiento
    with db.conexion() as con:
        con.execute("UPDATE interesados SET estatus_didi='En proceso de registro' WHERE tel='6640000005'")
    assert not any(p["tel"] == "6640000005" for p in cli.get("/admin/seguimiento", headers=h).json())


def test_zoe_nunca_manda_la_liga():
    from app import agente
    s = agente._sistema("6640000001", "")
    assert "didiglobal" not in s and "{registro_url}" not in s
    t = agente.sin_liga("Regístrate aquí: https://d.didiglobal.com/jesus ¡Listo!")
    assert "didiglobal" not in t and "Jesús te manda tu registro" in t


def test_registro_desde_la_pagina():
    r = cli.post("/api/registro", json={"nombre": "Laura", "tel": "664 555 1234", "zona": "Rosarito", "tiene_auto": "Sí"})
    assert r.status_code == 200
    with db.conexion() as con:
        f = con.execute("SELECT nombre, origen, liga_enviada FROM interesados WHERE tel='6645551234'").fetchone()
    assert f["nombre"] == "Laura" and f["origen"] == "Página web" and f["liga_enviada"]
    assert cli.post("/api/registro", json={"nombre": "X", "tel": "123"}).status_code == 422


def test_webhook_con_clave(monkeypatch):
    monkeypatch.setenv("WA_WEBHOOK_KEY", "secreta")
    assert cli.post("/webhook", json=webhook("6640000099", "Hola", "mk1")).status_code == 401
    assert cli.post("/webhook?k=mala", json=webhook("6640000099", "Hola", "mk2")).status_code == 401
    assert cli.post("/webhook?k=secreta", json=webhook("6640000099", "Hola", "mk3")).status_code == 200


def test_aviso_a_jesus_con_plantilla(monkeypatch):
    from app import herramientas, whatsapp, config
    object.__setattr__(config.CFG, "asesor_tel", "6640000000")
    whatsapp.ENVIADOS.clear()
    object.__setattr__(config.CFG, "plantilla_aviso", "")
    herramientas.avisar_asesor("6641112222", "Quiere\\nhablar")
    assert whatsapp.ENVIADOS[-1]["type"] == "text"
    object.__setattr__(config.CFG, "plantilla_aviso", "aviso_asesor")
    herramientas.avisar_asesor("6641112222", "Quiere\n\nhablar   con Jesús")
    m = whatsapp.ENVIADOS[-1]
    assert m["type"] == "template" and m["template"]["name"] == "aviso_asesor"
    assert [p["text"] for p in m["template"]["components"][0]["parameters"]] == ["6641112222", "Quiere hablar con Jesús"]
    object.__setattr__(config.CFG, "plantilla_aviso", "")
    object.__setattr__(config.CFG, "asesor_tel", "")


def test_mensaje_del_panel_no_pausa_y_reactivar_contesta():
    tel = "6640000077"
    db.reanudar(tel)
    eco = {"entry": [{"changes": [{"field": "smb_message_echoes", "value": {"message_echoes": [
        {"to": "521" + tel, "text": {"body": "Hola Lino 👋 Soy Jesús de Zona Este, tu aliado de DiDi. ¿Todo bien?"}}]}}]}]}
    cli.post("/webhook", json=eco)
    assert not db.en_pausa(tel)
    assert db.historial(tel, 5)[-1]["role"] == "assistant"
    # Un eco normal sí pausa; lo que escriba el chofer queda guardado sin respuesta
    eco["entry"][0]["changes"][0]["value"]["message_echoes"][0]["text"]["body"] = "Ahorita te marco"
    cli.post("/webhook", json=eco)
    assert db.en_pausa(tel)
    db.guardar_mensaje(tel, "user", "Hola Gaxi, quiero mi PIN para entrar a Mi cuenta")
    r = cli.post(f"/admin/reanudar/{tel}", headers={"x-admin-key": "clave-prueba"})
    assert r.status_code == 200 and r.json()["contesta_pendiente"] is True and not db.en_pausa(tel)
    assert db.historial(tel, 5)[-1]["role"] == "assistant"  # Gaxi ya contestó


def test_avisa_a_jesus_cuando_zoe_empieza_a_atender():
    from app import config
    object.__setattr__(config.CFG, "asesor_tel", "6640009900")
    object.__setattr__(config.CFG, "plantilla_cliente", "")
    try:
        whatsapp.ENVIADOS.clear()
        p = webhook("6640007701", "Hola, vi el anuncio", "aviso1")
        p["entry"][0]["changes"][0]["value"]["messages"][0]["referral"] = {
            "source_type": "ad", "source_id": "52608161557708", "headline": "Regresa a DiDi con 0% de comisión"}
        cli.post("/webhook", json=p)
        avisos = [m for m in whatsapp.ENVIADOS if m["to"].endswith("6640009900")]
        assert len(avisos) == 1
        cuerpo = avisos[0]["text"]["body"]
        assert "Gaxi está atendiendo" in cuerpo and "6640007701" in cuerpo
        assert "Regresa a DiDi con 0% de comisión" in cuerpo and "Cliente nuevo" in cuerpo
        # La misma plática no vuelve a avisar
        cli.post("/webhook", json=webhook("6640007701", "tengo auto 2015", "aviso2"))
        assert len([m for m in whatsapp.ENVIADOS if m["to"].endswith("6640009900")]) == 1
        # Si Jesús le escribe a Gaxi, no se avisa a sí mismo
        cli.post("/webhook", json=webhook("6640009900", "hola", "aviso3"))
        assert len([m for m in whatsapp.ENVIADOS if m["to"].endswith("6640009900") and "Gaxi está atendiendo" in m.get("text", {}).get("body", "")]) == 1
        # Con plantilla aprobada se usa la plantilla
        object.__setattr__(config.CFG, "plantilla_cliente", "aviso_cliente")
        cli.post("/webhook", json=webhook("6640007702", "info", "aviso4"))
        m = whatsapp.ENVIADOS[-2] if whatsapp.ENVIADOS[-1]["to"].endswith("6640007702") else whatsapp.ENVIADOS[-1]
        assert m["type"] == "template" and m["template"]["name"] == "aviso_cliente"
        assert all("\n" not in p["text"] for p in m["template"]["components"][0]["parameters"])
    finally:
        object.__setattr__(config.CFG, "asesor_tel", "")
        object.__setattr__(config.CFG, "plantilla_cliente", "")


def test_zoe_trae_la_guia_de_dudas_de_conductores():
    from app import agente
    p = agente._sistema("6640000001", "")
    assert "## Dudas de conductores" in p and "Retos y bonos" in p
    assert p.index("## Dudas de conductores") < p.index("Hoy es ") and "{fecha_hoy}" not in p
    assert "DiDi Aliado Autorizado · Zona Este" in p


def test_avisa_a_jesus_aunque_el_chat_este_en_pausa_y_anota_avisos_que_no_llegaron():
    from app import config, db as _db, plantillas
    object.__setattr__(config.CFG, "asesor_tel", "6640009911")
    object.__setattr__(config.CFG, "plantilla_cliente", "")
    try:
        whatsapp.ENVIADOS.clear()
        _db.pausar("6640007731", 12, "Jesús respondió desde la app")
        cli.post("/webhook", json=webhook("6640007731", "Hola, sigo interesado", "pausa1"))
        avisos = [m for m in whatsapp.ENVIADOS if m["to"].endswith("6640009911")]
        assert len(avisos) == 1 and "Te volvió a escribir" in avisos[0]["text"]["body"]
        # Gaxi no le contesta al cliente mientras Jesús lo atiende
        assert not [m for m in whatsapp.ENVIADOS if m["to"].endswith("6640007731")]
        # Meta avisa que no pudo entregar el aviso a Jesús (fuera de la ventana de 24 h)
        estado = {"entry": [{"changes": [{"field": "messages", "value": {"statuses": [{
            "id": "wamid.x", "status": "failed", "recipient_id": "5216640009911",
            "errors": [{"code": 131047, "title": "Re-engagement message"}]}]}}]}]}
        antes = plantillas._avisos_fallidos()
        cli.post("/webhook", json=estado)
        assert plantillas._avisos_fallidos() == antes + 1
        # Un mensaje fallido a otro número no se cuenta como aviso a Jesús
        estado["entry"][0]["changes"][0]["value"]["statuses"][0]["recipient_id"] = "5216640001234"
        cli.post("/webhook", json=estado)
        assert plantillas._avisos_fallidos() == antes + 1
    finally:
        object.__setattr__(config.CFG, "asesor_tel", "")


def test_gaxi_explica_antes_de_preguntar_y_sabe_lo_de_renta_y_anuencia():
    from app import agente
    p = agente._sistema("6640000002", "")
    assert "Explica antes de pedir datos" in p and "Saluda una sola vez" in p
    assert "$2,300 a $3,200" in p and "fronterizas o nacionales" in p and "no son obligatorios" in p
    assert "Jesús te escribe mañana a partir de las 9:00 am" in p
    assert p.index("## Dudas de conductores") < p.index("Hoy es ")


def test_si_la_ia_falla_el_cliente_recibe_respuesta_y_jesus_queda_avisado(monkeypatch):
    from app import agente, config, db as _db
    object.__setattr__(config.CFG, "mock_llm", False)
    monkeypatch.setattr(agente.time, "sleep", lambda s: None)
    llamadas = []

    class Roto:
        class messages:
            @staticmethod
            def create(**kw):
                llamadas.append(kw)
                raise RuntimeError("API caída")

    monkeypatch.setattr(agente, "_cliente", lambda: Roto)
    try:
        tel = "6640007741"
        _db.guardar_mensaje(tel, "assistant", "Hola, soy Gaxi")
        _db.guardar_mensaje(tel, "assistant", "¿Tienes auto?")
        r = agente.responder(tel, "Hola Gaxi, quiero información")
        assert "Jesús" in r and len(llamadas) == 2  # reintentó una vez
        assert llamadas[0]["messages"][0]["role"] == "user"  # nunca empieza con Gaxi
        assert _db.en_pausa(tel)  # Jesús quedó avisado y lo atiende él
    finally:
        object.__setattr__(config.CFG, "mock_llm", True)


def test_ordenar_junta_mensajes_seguidos_del_mismo_lado():
    from app import agente
    m = agente._ordenar([{"role": "assistant", "content": "a"}, {"role": "user", "content": "Vivo en el Pípila"},
                         {"role": "user", "content": "Tijuana"}, {"role": "assistant", "content": "x"},
                         {"role": "assistant", "content": "y"}, {"role": "user", "content": "hola"}])
    assert [x["role"] for x in m] == ["user", "assistant", "user"]
    assert m[0]["content"] == "Vivo en el Pípila\n\nTijuana"


def test_lista_de_espera_pide_curp_valida_y_aparece_en_el_panel():
    from app import herramientas
    tel = "6640007751"
    # Sin apellido o con CURP mal escrita no se anota
    r = herramientas.ejecutar("anotar_lista_espera", tel, {"nombre_completo": "Yazmín", "curp": "GOMY950312MBCRRZ09",
                                                            "zona": "Tijuana, El Pípila", "transmision": "ambos", "licencia": "si"})
    assert r["ok"] is False and r["falta"] == "nombre_completo"
    r = herramientas.ejecutar("anotar_lista_espera", tel, {"nombre_completo": "Yazmín Gómez Ruiz", "curp": "ABC123",
                                                            "zona": "Tijuana, El Pípila", "transmision": "ambos", "licencia": "si"})
    assert r["ok"] is False and r["falta"] == "curp"
    r = herramientas.ejecutar("anotar_lista_espera", tel, {"nombre_completo": "yazmín gómez ruiz", "curp": "gomy950312mbcrrz09",
                                                            "zona": "Tijuana, El Pípila", "transmision": "estandar", "licencia": "si",
                                                            "notas": "Puede en las tardes"})
    assert r["ok"] is True and r["lugar"] >= 1
    clave = {"x-admin-key": "clave-prueba"}
    d = cli.get("/admin/espera", headers=clave).json()
    f = next(x for x in d["lista"] if x["tel"] == tel)
    assert f["nombre"] == "Yazmín Gómez Ruiz" and f["curp"] == "GOMY950312MBCRRZ09" and f["transmision_txt"] == "Estándar"
    d = cli.post(f"/admin/espera/{tel}", headers=clave, json={"estatus": "asignado"}).json()
    assert next(x for x in d["lista"] if x["tel"] == tel)["estatus"] == "asignado"
    assert cli.get("/admin/espera").status_code == 401


def test_gaxi_solo_pide_curp_para_la_lista_de_espera():
    from app import agente
    p = agente._sistema("6640000003", "")
    assert "## Lista de espera de autos" in p and "La CURP solo se pide para la lista de espera" in p
    assert any(s["name"] == "anotar_lista_espera" for s in agente.herramientas.SCHEMAS)


def test_contesta_a_numero_de_estados_unidos():
    """Quien escribe desde un número +1 (Estados Unidos) recibe la respuesta en su mismo número, no en +52."""
    p = {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp", "contacts": [{"wa_id": "15415317339", "profile": {"name": "Albert"}}],
        "messages": [{"from": "15415317339", "id": "wamid.us1", "type": "text", "text": {"body": "Hola"},
                      "referral": {"headline": "Maneja con DiDi en la Zona Este"}}]}}]}]}
    n = len(whatsapp.ENVIADOS)
    cli.post("/webhook", json=p)
    assert len(whatsapp.ENVIADOS) > n and whatsapp.ENVIADOS[-1]["to"] == "15415317339"
    assert whatsapp.a_wa("5415317339") == "15415317339" and whatsapp.a_wa("6641234567") == "526641234567"
    r = cli.get("/admin/wa_numeros", headers={"x-admin-key": os.environ.get("ADMIN_KEY", "")})
    assert r.status_code == 200 and r.json().get("5415317339") == "15415317339"
