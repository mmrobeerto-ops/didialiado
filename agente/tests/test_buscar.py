"""Buscar a alguien por nombre o celular, en el panel y por WhatsApp (Jesús le pregunta a Gaxi)."""
import os

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from app import buscar, db, main, whatsapp  # noqa: E402
from app.config import CFG  # noqa: E402
from tests.test_control import H, cli, preparar  # noqa: E402


def datos():
    preparar()
    with db.conexion() as con:
        con.execute("INSERT INTO interesados(tel,nombre,origen,etapa,estatus_didi,creado,actualizado) VALUES "
                    "('6649990001','JOAQUIN ALEJANDRO CHACON LOPEZ','Reporte DiDi','En DiDi: En proceso de registro','En proceso de registro',1,1)")
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,detalle,viajes) VALUES ('6649990001','JOAQUIN ALEJANDRO CHACON LOPEZ','registro','Falta subir: INE',0)")
        con.execute("INSERT INTO notas(tel,texto,creado) VALUES ('6649990001','Pasa el jueves a la oficina',1)")


def test_busca_sin_acentos_ni_mayusculas_y_por_partes():
    datos()
    for q in ("Joaquín Chacón", "chacon", "joaq chac", "Alejandro Chacón López"):
        r = cli.get("/admin/buscar", params={"q": q}, headers=H).json()
        assert [x["tel"] for x in r["resultados"]] == ["6649990001"], q
        assert r["resultados"][0]["grupo_txt"] == "En proceso de registro" and r["resultados"][0]["detalle"] == "Falta subir: INE"
    assert cli.get("/admin/buscar", params={"q": "99900"}, headers=H).json()["resultados"][0]["nombre"].startswith("JOAQUIN")
    # Apellido mal escrito: sale como parecido
    r = cli.get("/admin/buscar", params={"q": "Joaquin Chacom"}, headers=H).json()
    assert r["resultados"][0]["tel"] == "6649990001" and not r["resultados"][0]["exacto"]
    assert cli.get("/admin/buscar", params={"q": "Zacarías"}, headers=H).json()["total"] == 0


def test_jesus_le_pregunta_a_zoe_por_whatsapp():
    datos()
    object.__setattr__(CFG, "asesor_tel", "526641112233")
    try:
        whatsapp.ENVIADOS.clear()
        main._atender({"tel": "6641112233", "texto": "busca Chacón"})
        t = whatsapp.ENVIADOS[-1]["text"]["body"]
        assert "JOAQUIN ALEJANDRO CHACON" in t and "6649990001" in t and "Falta subir: INE" in t and "Pasa el jueves" in t
        # Otra persona que escribe «busca …» no recibe datos de nadie
        whatsapp.ENVIADOS.clear()
        main._atender({"tel": "6640000077", "texto": "busca Chacón"})
        assert all("6649990001" not in m.get("text", {}).get("body", "") for m in whatsapp.ENVIADOS)
    finally:
        object.__setattr__(CFG, "asesor_tel", "")


def test_gaxi_ayuda_a_jesus_con_soporte_de_didi():
    from app import asesor
    object.__setattr__(CFG, "asesor_tel", "526641112233")
    try:
        whatsapp.ENVIADOS.clear()
        main._atender({"tel": "6641112233", "texto": "Me dice que la CURP ABCD740530HDFSNL01 ya está registrada, correo x@gmail.com"})
        t, m = whatsapp.ENVIADOS[-2]["text"]["body"], whatsapp.ENVIADOS[-1]["text"]["body"]
        assert "Recuperar cuenta" in t or "recuperación de cuenta" in t
        assert "CIUDAD" in t and "captura" in t and "reenvíes" in t and asesor.SEP not in t
        assert "ABCD740530HDFSNL01" not in t + m and "x@gmail.com" not in t + m and "No guardé la CURP" in t
        # El segundo mensaje es para reenviarlo tal cual al conductor: sin CURP, sin ligas
        assert m.startswith("Hola") and "Recuperar cuenta original" in m and "captura" in m
        assert "CURP:" not in m and "http" not in m
        whatsapp.ENVIADOS.clear()
        main._atender({"tel": "6641112233", "texto": "ayuda"})
        assert "busca" in whatsapp.ENVIADOS[-1]["text"]["body"]
        assert "999" in asesor.sin_ia("cuenta bloqueada") and asesor.SEP in asesor.sin_ia("cuenta bloqueada")
        assert asesor.partir("guía\n===MENSAJE===\nHola, tu CURP ABCD740530HDFSNL01")[1] == "Hola, tu CURP [CURP]"
        assert len(asesor.partir("solo guía")) == 1
        assert "Cambiar canal" in asesor.sin_ia("no le llega el sms")
        # A un conductor no le contesta el modo asesor
        whatsapp.ENVIADOS.clear()
        main._atender({"tel": "6640000077", "texto": "CURP ya registrada"})
        assert all("CIUDAD:" not in m.get("text", {}).get("body", "") for m in whatsapp.ENVIADOS)
    finally:
        object.__setattr__(CFG, "asesor_tel", "")
