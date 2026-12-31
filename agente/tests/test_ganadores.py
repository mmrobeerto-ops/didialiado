"""Competencia del mes, premios ganados y control de entregas."""
import os
import tempfile

os.environ.setdefault("MOCK_LLM", "1")
os.environ.setdefault("DB_PATH", "/tmp/prueba_zona_este.db")
os.environ.setdefault("FOTOS_DIR", tempfile.mkdtemp())
os.environ["ADMIN_KEY"] = "clave-prueba"

from fastapi.testclient import TestClient  # noqa: E402

from app import db, ganadores  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
ADM = {"x-admin-key": "clave-prueba"}


def preparar():
    ganadores.iniciar()
    with db.conexion() as con:
        for t in ("viajes_semana", "conductores", "premios_ganados", "podio_ocultos"):
            con.execute(f"DELETE FROM {t}")
        # Ana: nueva (alta 1 oct) · Beto: intermedio (alta julio) · Caro: veterana (alta enero)
        for tel, nom, alta in (("6640000001", "ANA LOPEZ", "2026-10-01"), ("6640000002", "BETO RUIZ", "2026-07-15"),
                               ("6640000003", "CARO DIAZ", "2026-01-10")):
            con.execute("INSERT INTO conductores(tel,nombre,alta) VALUES (?,?,?)", (tel, nom, alta))
        filas = [("6640000001", "2026-10-06", 70), ("6640000001", "2026-10-13", 80),  # Bienvenida: 150 en 30 días
                 ("6640000001", "2026-11-03", 200), ("6640000001", "2026-11-10", 200), ("6640000001", "2026-11-17", 260),  # 660 nov → Oro E1
                 ("6640000002", "2026-11-03", 420),  # 420 nov → Plata E2 (400)
                 ("6640000003", "2026-09-08", 460), ("6640000003", "2026-10-06", 470), ("6640000003", "2026-11-03", 455),  # Lealtad
                 ("6640000003", "2026-12-08", 980), ("6640000002", "2026-12-08", 300)]  # diciembre en curso
        for tel, corte, v in filas:
            con.execute("INSERT INTO viajes_semana(tel,corte,viajes,horas) VALUES (?,?,?,10)", (tel, corte, v))


def test_competencia_y_ganadores_por_etapa():
    preparar()
    assert cli.get("/admin/competencia").status_code == 401
    c = cli.get("/admin/competencia", headers=ADM).json()
    assert c["mes"] == "2026-12" and c["en_curso"]
    assert [(f["nombre"], f["viajes"], f["lugar"]) for f in c["filas"]] == [("CARO DIAZ", 980, 1), ("BETO RUIZ", 300, 2)]
    assert c["filas"][0]["mayor_calificado"] and c["filas"][0]["primero_900"] and c["filas"][1]["etapa"] == "e2"
    assert c["filas"][1]["siguiente"] == {"nombre": "Premio Mayor", "meta": 750, "faltan": 450} and c["premio_mayor"] == 3000
    nov = cli.get("/admin/competencia?mes=2026-11", headers=ADM).json()
    ana = next(f for f in nov["filas"] if f["nombre"] == "ANA LOPEZ")
    assert ana["etapa"] == "e1" and not ana["mayor_calificado"]
    assert {e["etapa"] for e in nov["etapas"]} == {"e1", "e2", "e3"}

    g = cli.get("/admin/ganadores", headers=ADM).json()
    got = {(f["nombre"], f["mes"], f["dinamica"]) for f in g["filas"]}
    # Los premios de 2026 ya se anotaron aparte: la dinámica nueva empieza en 2027
    assert got == set()
    with db.conexion() as con:  # un premio de prueba para revisar la entrega
        con.execute("""INSERT INTO premios_ganados(tel, nombre, mes, dinamica, premio, viajes, etapa, creado)
                       VALUES ('6640000001','ANA LOPEZ','2026-10','Bienvenida','Bienvenida',130,'e1',0)""")
    g = cli.get("/admin/ganadores", headers=ADM).json()
    assert g["pendientes"] == 1 and g["entregados"] == 0

    # entregar; volver a sincronizar no duplica ni pierde el estado
    gid = g["filas"][0]["id"]
    assert cli.post(f"/admin/ganadores/{gid}/entregar", json={"nota": "Lavado"}, headers=ADM).status_code == 200
    g2 = cli.get("/admin/ganadores", headers=ADM).json()
    assert g2["entregados"] == 1 and g2["nuevos"] == 0 and len(g2["filas"]) == 1
    pub = cli.get("/api/ganadores").json()["ganadores"]
    assert pub == [{"nombre": "Ana L.", "mes": "octubre 2026", "dinamica": "Bienvenida", "premio": "Bienvenida"}]

    # Premio Mayor: solo a quien llegó a 750
    assert cli.post("/admin/ganadores/mayor", json={"tel": "6640000002", "mes": "2026-12"}, headers=ADM).status_code == 400
    assert cli.post("/admin/ganadores/mayor", json={"tel": "6640000003", "mes": "2026-12"}, headers=ADM).status_code == 200
    c = cli.get("/admin/competencia", headers=ADM).json()
    assert c["filas"][0]["mayor_ganador"]


def test_reiniciar_premios():
    from fastapi.testclient import TestClient
    from app.main import app
    from app import ganadores, puntos
    cli = TestClient(app)
    ganadores.iniciar()
    puntos.iniciar()
    with db.conexion() as con:
        con.execute("INSERT OR IGNORE INTO premios_ganados(tel,nombre,mes,dinamica,premio,viajes,etapa,creado) VALUES ('6640001234','X','2026-11','Bienvenida','Lavado',130,'e1',0)")
        con.execute("INSERT INTO canjes(tel,premio,puntos,creado) VALUES ('6640001234','Lavado de auto',600,0)")
    H = {"x-admin-key": "clave-prueba"}
    assert cli.post("/admin/premios/reiniciar", headers=H, json={"confirmar": "no"}).status_code == 400
    r = cli.post("/admin/premios/reiniciar", headers=H, json={"confirmar": "BORRAR"}).json()
    assert r["premios_borrados"] >= 1 and r["canjes_borrados"] >= 1
    with db.conexion() as con:
        assert con.execute("SELECT COUNT(*) n FROM premios_ganados").fetchone()["n"] == 0
    assert cli.post("/admin/premios/reiniciar", json={"confirmar": "BORRAR"}).status_code == 401
