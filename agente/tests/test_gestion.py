"""Embudo como lo mide DiDi, reporte mensual para DiDi, campañas y agenda de citas."""
import os
from datetime import datetime

os.environ.setdefault("MOCK_LLM", "1")
os.environ["ADMIN_KEY"] = "clave-prueba"

from fastapi.testclient import TestClient  # noqa: E402

from app import db, gestion  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
H = {"x-admin-key": "clave-prueba"}
DIC = datetime(2026, 12, 5).timestamp()


def preparar():
    gestion.iniciar()
    with db.conexion() as con:
        for t in ("conductores", "viajes_semana", "dia_lista", "interesados", "mensajes", "escalamientos",
                  "validaciones", "premios_ganados", "citas", "campanas"):
            con.execute(f"DELETE FROM {t}")
        # 4 prospectos de diciembre: 2 llegaron por el anuncio "estudiante", 1 por "mujeres", 1 sin campaña
        for tel, msg in (("6643000001", "Hola Gaxi, soy estudiante y quiero manejar"),
                         ("6643000002", "hola soy ESTUDIANTE"),
                         ("6643000003", "Hola, vi lo de Mujeres al volante"),
                         ("6643000004", "info")):
            con.execute("INSERT INTO interesados(tel,nombre,creado,actualizado) VALUES (?,?,?,?)", (tel, "X", DIC, DIC))
            con.execute("INSERT INTO mensajes(tel,rol,contenido,ts) VALUES (?,?,?,?)", (tel, "user", msg, DIC))
            con.execute("INSERT INTO mensajes(tel,rol,contenido,ts) VALUES (?,?,?,?)", (tel, "assistant", "estudiante", DIC))
        # Uno de noviembre no cuenta para diciembre
        con.execute("INSERT INTO interesados(tel,nombre,creado) VALUES ('6643000009','Y',?)", (datetime(2026, 11, 20).timestamp(),))
        # 001 y 002 ya tienen cuenta; 001 hizo 130 viajes, 002 ninguno
        con.execute("INSERT INTO conductores(tel,nombre,alta) VALUES ('6643000001','A','2026-12-01')")
        con.execute("INSERT INTO conductores(tel,nombre,alta) VALUES ('6643000002','B','2026-12-02')")
        con.execute("INSERT INTO conductores(tel,nombre,alta) VALUES ('6643000010','C','2026-06-01')")
        con.execute("INSERT INTO viajes_semana(tel,corte,viajes) VALUES ('6643000001','2026-12-08',40)")
        con.execute("INSERT INTO viajes_semana(tel,corte,viajes) VALUES ('6643000001','2026-12-15',90)")
        con.execute("INSERT INTO viajes_semana(tel,corte,viajes) VALUES ('6643000010','2026-12-15',20)")
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,detalle,viajes) VALUES ('6643000002','B','listo','',0)")
        con.execute("INSERT INTO escalamientos(tel,motivo,creado) VALUES ('6643000004','duda',?)", (DIC,))
        # No son prospectos: el veterano 010 escribió por soporte y 011 solo viene del reporte de DiDi
        con.execute("INSERT INTO interesados(tel,nombre,creado) VALUES ('6643000010','C',?)", (datetime(2026, 12, 20).timestamp(),))
        con.execute("INSERT INTO interesados(tel,nombre,origen,estatus_didi,creado) VALUES ('6643000011','D','Reporte DiDi','En proceso',?)", (DIC,))


def test_embudo_del_mes_y_reporte_para_didi():
    preparar()
    e = cli.get("/admin/embudo", params={"mes": "2026-12"}, headers=H).json()
    assert [x["n"] for x in e["etapas"]] == [4, 2, 1, 1]
    assert e["etapas"][1]["pasa"] == 0.5 and e["etapas"][0]["pasa"] is None
    assert e["fuera"] == {"del_reporte": 1, "soporte": 1}
    assert e["altas"] == 2 and e["primeros_viajes"] == 1  # el veterano no cuenta como primer viaje and e["activos"] == 2 and e["viajes_mes"] == 150
    assert e["dias_a_primer_viaje"] is not None and e["hoy"]["listo"] == 1
    r = cli.get("/admin/reporte-didi", params={"mes": "2026-12"}, headers=H).json()
    t = r["texto"]
    assert "Reporte de diciembre 2026" in t.lower() or "diciembre" in t.lower()
    assert "Prospectos atendidos por WhatsApp: 4" in t and "Casos de soporte pasados a Jesús: 1" in t
    # Solo totales: ni nombres ni teléfonos
    assert "6643000001" not in t and "CURP:" not in t
    assert cli.get("/admin/reporte-didi", headers={"x-admin-key": "mala"}).status_code in (401, 403)


def test_cuenta_en_didi_incluye_registro_en_proceso():
    preparar()
    with db.conexion() as con:
        con.execute("UPDATE interesados SET estatus_didi='En proceso' WHERE tel='6643000003'")
    e = cli.get("/admin/embudo", params={"mes": "2026-12"}, headers=H).json()
    assert [x["n"] for x in e["etapas"]] == [4, 3, 1, 1]


def test_costo_por_campana():
    preparar()
    cli.post("/admin/campanas", headers=H, json={"mes": "2026-12", "nombre": "Estudiantes", "palabra": "estudiante", "gasto": 600})
    c = cli.post("/admin/campanas", headers=H, json={"mes": "2026-12", "nombre": "Mujeres", "palabra": "mujeres", "gasto": 300}).json()
    est, muj = c["campanas"]
    assert (est["prospectos"], est["cuenta"], est["primer_viaje"], est["por_prospecto"], est["por_conductor"]) == (2, 2, 1, 300, 600)
    assert (muj["prospectos"], muj["primer_viaje"], muj["por_conductor"]) == (1, 0, None)
    assert c["sin_campana"] == 1 and c["gasto"] == 900 and c["por_conductor_total"] == 900
    c = cli.delete(f"/admin/campanas/{muj['id']}", headers=H).json()
    assert len(c["campanas"]) == 1


def test_agenda_de_citas():
    preparar()
    a = cli.post("/admin/agenda", headers=H, json={"nombre": "Luis", "tel": "664 300 0001", "cuando": "2000-01-01T10:00",
                                                   "tipo": "visita", "nota": "Trae su licencia"}).json()
    assert a["pendientes"] == 1 and a["vencidas"] == 1 and a["citas"][0]["tel"] == "6643000001"
    assert cli.post("/admin/agenda", headers=H, json={"nombre": "X", "cuando": "2026-12-24", "tipo": "otro"}).status_code == 400
    a = cli.post(f"/admin/agenda/{a['citas'][0]['id']}/hecho", headers=H).json()
    assert a["pendientes"] == 0 and a["citas"][0]["hecho"]


def test_embudo_dice_quienes_estan_en_proceso_rechazados_y_listos():
    preparar()
    with db.conexion() as con:
        con.execute("DELETE FROM dia_lista")
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,detalle) VALUES ('6649990001','ANA RUIZ','rechazado','Documento rechazado: Licencia')")
        con.execute("INSERT INTO dia_lista(tel,nombre,grupo,detalle) VALUES ('6649990002','LUIS PAZ','listo','Listo para conducir')")
    e = cli.get("/admin/embudo", params={"mes": "2026-12"}, headers=H).json()
    assert e["hoy"] == {"registro": 0, "rechazado": 1, "listo": 1}
    assert e["hoy_gente"]["rechazado"] == [{"tel": "6649990001", "nombre": "ANA RUIZ", "detalle": "Documento rechazado: Licencia"}]
    assert e["hoy_gente"]["listo"][0]["nombre"] == "LUIS PAZ"
