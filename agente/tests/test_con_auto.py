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


def test_filtro_socio_sin_auto(monkeypatch):
    con_auto.iniciar()
    with db.conexion() as con:
        con.execute("DELETE FROM interesados WHERE tel LIKE '66477%'")
    monkeypatch.setattr(plantillas, "activa", lambda clave: "")
    antes = config.CFG.asesor_tel
    object.__setattr__(config.CFG, "asesor_tel", "6640000000")
    whatsapp.ENVIADOS.clear()
    try:
        herramientas.registrar_interesado("6647700001", "Rosa Márquez", "Tijuana, El Florido", "No")
        ok = {"licencia_2_anios": "si", "carta_antecedentes": "puede_tramitar", "deposito_6000": "si",
              "aval": "casa_propia", "visita_domicilio": "si", "doping": "si"}
        # le falta el depósito: no avisa
        r = herramientas.ejecutar("filtro_socio", "6647700001", {**ok, "deposito_6000": "no"})
        assert r["cumple"] is False and any("6,000" in f for f in r["faltan"]) and not whatsapp.ENVIADOS
        # ya cumple: avisa a Jesús una sola vez y no pausa a Gaxi
        r = herramientas.ejecutar("filtro_socio", "6647700001", {**ok, "notas": "junta el depósito en quincena"})
        assert r["cumple"] and r["avisado"]
        herramientas.ejecutar("filtro_socio", "6647700001", ok)
        avisos = [t for t in _textos() if "pasa el filtro" in t]
        assert len(avisos) == 1 and "Casa propia" in avisos[0]
        assert not db.en_pausa("6647700001")
        d = cli.get("/admin/con-auto", headers=H).json()
        x = next(p for p in d["pendientes"] if p["tel"] == "6647700001")
        assert x["tipo"] == "filtro" and "Carta de no antecedentes" in x["filtro_txt"]
        # sin aval ni casa propia no cumple
        r = herramientas.ejecutar("filtro_socio", "6647700002", {**ok, "aval": "ninguno"})
        assert r["cumple"] is False
    finally:
        object.__setattr__(config.CFG, "asesor_tel", antes)


def test_dueno_de_autos_quiere_ser_socio():
    """Un dueño de autos queda en «Llamar primero», Jesús recibe aviso y Gaxi NO se pausa."""
    from app import db, herramientas, whatsapp
    tel = "6647770001"
    n = len(whatsapp.ENVIADOS)
    r = herramientas.ejecutar("registrar_socio", tel, {"nombre": "Franco", "autos": "5", "modelos": "Versa 2019"})
    assert r["ok"] and "no uses pasar_con_asesor" in r["mensaje"] and "renta semanal" in r["mensaje"]
    assert not db.en_pausa(tel)
    if herramientas.CFG.asesor_tel:
        assert len(whatsapp.ENVIADOS) > n and "socio" in str(whatsapp.ENVIADOS[-1]).lower()
    herramientas.ejecutar("registrar_socio", tel, {"renta_semanal": "$3,000"})
    lista = cli.get("/admin/con-auto", headers=H).json()["pendientes"]
    f = next(x for x in lista if x["tel"] == tel)
    assert f["tipo"] == "socio" and "Autos: 5" in f["socio_txt"] and "$3,000" in f["socio_txt"] and "Versa" in f["socio_txt"]
