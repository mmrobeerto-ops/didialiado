"""Premios 2027: puntos canjeables, constancia, Premio Mayor al primero en llegar a 750 y premios del año."""
import os
import tempfile

os.environ.setdefault("MOCK_LLM", "1")
os.environ.setdefault("DB_PATH", "/tmp/prueba_zona_este.db")
os.environ.setdefault("FOTOS_DIR", tempfile.mkdtemp())
os.environ["ADMIN_KEY"] = "clave-prueba"

from datetime import date  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db, herramientas, presupuesto, puntos  # noqa: E402
from app.main import app  # noqa: E402

cli = TestClient(app)
ADM = {"x-admin-key": "clave-prueba"}
HOY = date(2026, 12, 15)


@pytest.fixture
def datos(monkeypatch):
    """Datos de 2026, así que los puntos empiezan a contar en octubre para la prueba."""
    monkeypatch.setattr(puntos, "INICIO_PUNTOS", "2026-10")
    monkeypatch.setattr(puntos, "INICIO_SEMANA", date(2026, 9, 28))
    puntos.iniciar()
    with db.conexion() as con:
        for t in ("viajes_semana", "conductores", "canjes"):
            con.execute(f"DELETE FROM {t}")
        for tel, nom, alta in (("6645550001", "ANA LOPEZ", "2026-06-01"), ("6645550002", "BETO RUIZ", "2026-06-01"),
                               ("6645550003", "CARO DIAZ", "2026-06-01")):
            con.execute("INSERT INTO conductores(tel,nombre,alta) VALUES (?,?,?)", (tel, nom, alta))
        filas = [  # noviembre: 4 semanas (cortes del domingo 8, 15, 22 y 29)
            ("6645550001", "2026-11-08", 300), ("6645550001", "2026-11-15", 300), ("6645550001", "2026-11-22", 320),
            ("6645550001", "2026-11-29", 100),  # Ana: 1,020 → llega a 750 la semana del 22
            ("6645550002", "2026-11-08", 450), ("6645550002", "2026-11-15", 460),  # Beto: llega a 750 la semana del 15 (primero)
            ("6645550003", "2026-11-08", 20), ("6645550003", "2026-11-15", 16), ("6645550003", "2026-11-22", 15),
            ("6645550003", "2026-11-29", 30),  # Caro: medio tiempo, constancia cumplida (15+ cada semana)
            ("6645550003", "2026-09-13", 500),  # septiembre: antes del inicio, no suma puntos
            ("6645550001", "2026-12-13", 200), ("6645550003", "2026-12-13", 10),  # diciembre en curso
        ]
        for tel, corte, v in filas:
            con.execute("INSERT INTO viajes_semana(tel,corte,viajes,horas) VALUES (?,?,?,10)", (tel, corte, v))
    yield


def test_puntos_constancia_y_saldo(datos):
    with db.conexion() as con:
        caro = puntos.estado(con, "6645550003", HOY)
        ana = puntos.estado(con, "6645550001", HOY)
        beto = puntos.estado(con, "6645550002", HOY)
    # Caro: 81 viajes (sep no cuenta) + 100 de constancia de noviembre; diciembre (10) aún no cierra
    assert caro["viajes_que_suman"] == 91 and caro["meses_constancia"] == ["2026-11"] and caro["saldo"] == 191
    assert caro["siguiente"] == {"premio": "Lavado de auto", "puntos": 600, "faltan": 409}
    assert not caro["constancia_mes"]["va_bien"]  # 10 viajes en la semana de diciembre
    # Ana: 1,220 viajes; constancia de noviembre también (100+ cada semana) → 1,320
    assert ana["saldo"] == 1320 and "Recarga de gas del aire acondicionado (tanque chico)" in ana["alcanza_para"]
    assert ana["siguiente"]["premio"] == "Recarga de gas del aire acondicionado (tanque grande)" and ana["siguiente"]["faltan"] == 80
    # Beto faltó dos semanas de noviembre: sin constancia
    assert beto["saldo"] == 910 and beto["meses_constancia"] == []


def test_puntos_se_pierden_con_60_dias_sin_viajes(datos):
    with db.conexion() as con:
        con.execute("INSERT INTO viajes_semana(tel,corte,viajes,horas) VALUES ('6645550002','2027-02-21',40,5)")
        e = puntos.estado(con, "6645550002", date(2027, 2, 20))
    assert e["viajes_que_suman"] == 40  # regresó después de más de 60 días: empieza de cero
    with db.conexion() as con:
        e = puntos.estado(con, "6645550002", date(2027, 6, 1))
    assert e["vencidos"] and e["saldo"] == 0


def test_premio_mayor_al_primero_en_llegar_a_750(datos):
    with db.conexion() as con:
        c = puntos.carrera_mayor(con, "2026-11")
    assert c["primero"] == "6645550002" and set(c["llegaron"]) == {"6645550001", "6645550002"}
    assert c["viajes_equipo"] == 2011 and c["monto"] == 3000
    assert puntos.monto_mayor(0) == 3000 and puntos.monto_mayor(20000) == 3000  # premio fijo
    g = cli.get("/admin/ganadores", headers=ADM).json()
    mayor = [f for f in g["filas"] if f["dinamica"] == "Premio Mayor"]
    assert [(f["nombre"], f["mes"]) for f in mayor] == [("BETO RUIZ", "2026-11")] and "$3,000" in mayor[0]["premio"]


def test_canjes_desde_el_panel(datos):
    assert cli.get("/admin/puntos").status_code == 401
    d = cli.get("/admin/puntos", headers=ADM).json()
    assert [c["puntos"] for c in d["catalogo"]] == [600, 800, 1000, 1200, 1300, 1400, 2000]
    ana = next(f for f in d["filas"] if f["tel"] == "6645550001")
    assert ana["saldo"] == ana["viajes_que_suman"] + ana["puntos_constancia"]
    r = cli.post("/admin/puntos/canje", json={"tel": "6645550003", "premio": "Lavado de auto"}, headers=ADM)
    assert r.status_code == 400 and "faltan" in r.json()["detail"].lower()
    d = cli.post("/admin/puntos/canje", json={"tel": "6645550001", "premio": "Recarga de gas del aire acondicionado (tanque chico)"}, headers=ADM).json()
    ana2 = next(f for f in d["filas"] if f["tel"] == "6645550001")
    assert ana2["saldo"] == ana["saldo"] - 1000 and d["canjes"][0]["premio"] == "Recarga de gas del aire acondicionado (tanque chico)"
    d = cli.delete(f"/admin/puntos/canje/{d['canjes'][0]['id']}", headers=ADM).json()
    assert next(f for f in d["filas"] if f["tel"] == "6645550001")["saldo"] == ana["saldo"]


def test_lo_que_ve_gaxi_y_los_avisos(datos):
    d = herramientas.consultar_mis_viajes("6645550003")
    assert d["puntos"]["saldo"] == 191 and d["premio_mayor"]["meta"] == 750
    assert any(x.startswith("Puntos: 1 viaje = 1 punto") for x in d["lo_que_puede_ganar"])
    assert any("primero en llegar a 750" in x for x in d["lo_que_puede_ganar"])
    assert not any("Bienvenida" in x for x in d["lo_que_puede_ganar"])  # ya no es nueva
    assert presupuesto.variables_avance("6645550003") == ["Caro", "191 puntos", "409 puntos", "tu lavado de auto"]
    assert any(x.startswith("Bienvenida: 120") for x in herramientas.dinamicas_de("e1"))


def test_etapa_por_antiguedad():
    e = herramientas.etapa
    assert e("2026-12-01", HOY) == "e1" and e("2026-09-15", HOY) == "e2" and e("2026-07-15", HOY) == "e3"
    assert e(None, HOY) is None and e("no-es-fecha", HOY) is None


def test_premios_finales_con_meta_de_100_activos(datos):
    with db.conexion() as con:
        a = puntos.anual(con, "2026")
    assert a["meta_activos"] == 100 and "100 conductores activos" in a["condicion"]
    assert "vuelo redondo para 2" in a["premios"]["viajes"].lower() and "Liga MX" in a["premios"]["semanas"]
    assert a["activos_mes"] == "2026-12" and a["activos"] == 2  # Ana y Caro tienen viajes en diciembre
    assert [f["nombre"] for f in a["por_viajes"]][:1] == ["ANA LOPEZ"]
    lista = herramientas.ejecutar("consultar_mis_viajes", "6645550001", {}).get("lo_que_puede_ganar", [])
    assert any("vuelo redondo" in x and "Liga MX" in x and "100 conductores activos" in x and "un mes antes" in x for x in lista)
