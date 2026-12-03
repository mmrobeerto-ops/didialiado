"""Dinámicas por etapa: lo que cada chofer puede ganar según su antigüedad con Aliado Zona Este."""
import os

os.environ.setdefault("MOCK_LLM", "1")

from datetime import date  # noqa: E402

from app import db, herramientas, presupuesto  # noqa: E402

HOY = date(2026, 12, 15)


def test_etapa_por_antiguedad():
    e = herramientas.etapa
    assert e("2026-12-01", HOY) == "e1"
    assert e("2026-09-16", HOY) == "e1"  # cumple 3 meses el 16 de diciembre
    assert e("2026-09-15", HOY) == "e2"  # mes 4
    assert e("2026-07-16", HOY) == "e2"  # mes 5
    assert e("2026-07-15", HOY) == "e3"  # mes 6 en adelante
    assert e(None, HOY) is None and e("no-es-fecha", HOY) is None


def test_cambio_de_etapa():
    c = herramientas.cambio_de_etapa("2026-09-20", HOY)
    assert c["fecha"] == "2026-12-20" and c["pasa_a"] == "Etapa 2 · Intermedios"
    assert any("400 viajes" in x for x in c["dinamicas"]) and any("750 viajes" in x for x in c["dinamicas"])
    assert herramientas.cambio_de_etapa("2026-01-01", HOY) is None  # veterano


def test_lo_que_puede_ganar_por_etapa():
    d1, d2, d3 = (herramientas.dinamicas_de(e) for e in ("e1", "e2", "e3"))
    assert any(x.startswith("Bienvenida: 120") for x in d1) and any("Meta Oro: 650" in x for x in d1)
    assert not any("Bienvenida" in x for x in d2) and any("Meta Plata: 400" in x for x in d2)
    assert any("Lealtad: mínimo 450" in x for x in d3) and not any("Meta" in x for x in d3)
    for d in (d1, d2, d3):  # para todos
        assert any("Premio Mayor" in x and "950" in x for x in d) and any("Recomienda" in x for x in d)


def test_lealtad_cuenta_meses_seguidos():
    l = herramientas.lealtad({"2026-10": 500, "2026-11": 460, "2026-12": 120}, HOY)
    assert l["meses_seguidos_cumplidos"] == 2 and l["mes_en_curso"] == 3 and l["faltan_este_mes"] == 330
    l = herramientas.lealtad({"2026-10": 500, "2026-11": 300, "2026-12": 120}, HOY)
    assert l["meses_seguidos_cumplidos"] == 0 and l["mes_en_curso"] == 1  # noviembre no llegó a 450


def _chofer(tel, nombre, alta, viajes):
    with db.conexion() as con:
        con.execute("DELETE FROM viajes_semana WHERE tel=?", (tel,))
        con.execute("INSERT OR REPLACE INTO conductores(tel,nombre,alta,actualizado) VALUES (?,?,?,date('now'))", (tel, nombre, alta))
        con.execute("INSERT INTO viajes_semana(tel,corte,viajes,horas) VALUES (?, date('now','start of month','+6 days'), ?, 40)",
                    (tel, viajes))


def test_intermedio_y_su_aviso():
    presupuesto.iniciar()
    _chofer("6643330001", "ANA LOPEZ", None, 0)
    with db.conexion() as con:  # alta hace 4 meses → Etapa 2
        con.execute("UPDATE conductores SET alta=date('now','-4 months','-1 day') WHERE tel='6643330001'")
        con.execute("UPDATE viajes_semana SET viajes=500 WHERE tel='6643330001'")
    d = herramientas.consultar_mis_viajes("6643330001")
    assert d["etapa"].startswith("Etapa 2 · Intermedios") and "bienvenida" not in d
    assert d["nivel_logrado"].startswith("Meta Plata") and d["siguiente_meta"]["faltan"] == 250  # Oro: 750
    assert "vale de gasolina" in d["siguiente_meta"]["premio"]
    v = presupuesto.variables_avance("6643330001")
    assert v == ["Ana", "500 viajes este mes", "250 viajes",
                 "la Meta Oro de tu Etapa 2 · Intermedios (fundas de asientos, tapetes de uso rudo o vale de gasolina de $400)"]


def test_veterano_va_por_lealtad():
    _chofer("6643330002", "PEDRO RUIZ", None, 200)
    with db.conexion() as con:
        con.execute("UPDATE conductores SET alta=date('now','-8 months') WHERE tel='6643330002'")
    d = herramientas.consultar_mis_viajes("6643330002")
    assert d["etapa"].startswith("Etapa 3 · Veteranos") and "siguiente_meta" not in d
    assert d["lealtad"]["faltan_este_mes"] == 250 and "cambio_de_etapa_pronto" not in d
    v = presupuesto.variables_avance("6643330002")
    assert v[2] == "250 viajes" and "mes 1 de 3 de tu premio Lealtad" in v[3]


def test_meta_maxima_lleva_al_premio_mayor():
    _chofer("6643330003", "RAUL DIAZ", None, 700)
    with db.conexion() as con:
        con.execute("UPDATE conductores SET alta=date('now','-50 days') WHERE tel='6643330003'")
    d = herramientas.consultar_mis_viajes("6643330003")
    assert isinstance(d["siguiente_meta"], str) and "950" in d["siguiente_meta"]
    assert d["premio_mayor"]["faltan_para_el_minimo"] == 250
    assert presupuesto.variables_avance("6643330003")[2] == "250 viajes"
