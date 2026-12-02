"""Muro "Nuestro equipo": foto + comentario de choferes del reporte, con revisión antes de publicar."""
import io
import os
import tempfile

os.environ.setdefault("MOCK_LLM", "1")
os.environ.setdefault("DB_PATH", "/tmp/prueba_zona_este.db")
os.environ["FOTOS_DIR"] = tempfile.mkdtemp()
os.environ["ADMIN_KEY"] = "clave-prueba"

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app import db, equipo  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
ADM = {"x-admin-key": "clave-prueba"}


def jpg_con_gps():
    img = Image.new("RGB", (1200, 800), (255, 95, 20))
    exif = Image.Exif()
    exif[0x010F] = "Samsung"  # fabricante, para comprobar que se borra el EXIF
    b = io.BytesIO()
    img.save(b, "JPEG", exif=exif)
    return b.getvalue()


def enviar(tel, comentario="¡Manejar en la Zona Este sí deja!", acepto="1", foto=None, ip="1.1.1.1"):
    equipo._ULTIMOS.clear()
    return cli.post("/api/equipo", data={"tel": tel, "comentario": comentario, "acepto": acepto},
                    files={"foto": ("yo.jpg", foto or jpg_con_gps(), "image/jpeg")})


def preparar():
    for f in os.listdir(os.environ["FOTOS_DIR"]):
        os.remove(os.path.join(os.environ["FOTOS_DIR"], f))
    with db.conexion() as con:
        con.execute("DELETE FROM equipo")
        con.execute("INSERT OR REPLACE INTO conductores(tel,nombre,origen,estatus,actualizado) VALUES ('6641230001','JORGE CASTAÑEDA LOPEZ','Nuevo','Conductor activo','2026-12-01')")
        con.execute("INSERT OR REPLACE INTO viajes_semana(tel,corte,viajes,horas) VALUES ('6641230001','2026-11-24',50,10)")
        con.execute("INSERT OR REPLACE INTO viajes_semana(tel,corte,viajes,horas) VALUES ('6641230001','2026-12-01',83,20)")


def test_solo_choferes_del_equipo():
    preparar()
    r = enviar("6649999999")
    assert r.status_code == 404


def test_validaciones():
    preparar()
    assert enviar("6641230001", acepto="").status_code == 422
    assert enviar("6641230001", comentario="x").status_code == 422
    assert enviar("6641230001", foto=b"no es imagen").status_code == 422


def test_flujo_completo_revision_y_muro():
    preparar()
    r = enviar("+52 664 123 0001")
    assert r.status_code == 200 and r.json()["nombre"] == "Jorge C."
    # pendiente: no sale en el muro
    assert cli.get("/api/equipo").json() == []
    lista = cli.get("/admin/equipo", headers=ADM).json()
    assert lista[0]["estado"] == "pendiente" and lista[0]["viajes"] == 83
    # la foto se recorta a 600x600 y sin EXIF
    f = cli.get("/admin/equipo/foto/6641230001", headers=ADM)
    img = Image.open(io.BytesIO(f.content))
    assert img.size == (600, 600) and not img.getexif()
    assert cli.post("/admin/equipo/6641230001/aprobar", headers=ADM).status_code == 200
    muro = cli.get("/api/equipo").json()
    assert muro[0]["nombre"] == "Jorge C." and muro[0]["viajes"] == 83 and muro[0]["corte"] == "2026-12-01"
    assert "tel" not in muro[0] and "6641230001" not in str(muro)
    assert cli.get(muro[0]["foto"]).status_code == 200


def test_reenvio_vuelve_a_revision_y_borra_foto_vieja():
    preparar()
    enviar("6641230001")
    cli.post("/admin/equipo/6641230001/aprobar", headers=ADM)
    vieja = cli.get("/api/equipo").json()[0]["foto"]
    enviar("6641230001", comentario="Nuevo comentario")
    assert cli.get("/api/equipo").json() == []
    assert cli.get(vieja).status_code == 404
    assert len(os.listdir(os.environ["FOTOS_DIR"])) == 1


def test_admin_protegido_y_borrar():
    preparar()
    enviar("6641230001")
    assert cli.get("/admin/equipo").status_code == 401
    assert cli.post("/admin/equipo/6641230001/aprobar").status_code == 401
    assert cli.post("/admin/equipo/6641230001/borrar", headers=ADM).status_code == 200
    assert cli.get("/admin/equipo", headers=ADM).json() == []
    assert os.listdir(os.environ["FOTOS_DIR"]) == []


def test_nombre_corto():
    assert equipo.nombre_corto("ana") == "Ana"
    assert equipo.nombre_corto("") == "Conductor"
