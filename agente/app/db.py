"""Base de datos SQLite: conversaciones, interesados, conductores (del reporte de DiDi) y pausas."""
import sqlite3
import time
from contextlib import contextmanager

from .config import CFG

ESQUEMA = """
CREATE TABLE IF NOT EXISTS mensajes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tel TEXT NOT NULL, rol TEXT NOT NULL, contenido TEXT NOT NULL, ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_mensajes_tel ON mensajes(tel, id);
CREATE TABLE IF NOT EXISTS procesados (wa_id TEXT PRIMARY KEY, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS interesados (
  tel TEXT PRIMARY KEY, nombre TEXT, zona TEXT, tiene_auto TEXT, notas TEXT,
  etapa TEXT DEFAULT 'Interesado', origen TEXT DEFAULT 'Agente WhatsApp', creado REAL, actualizado REAL,
  liga_enviada REAL, registro_llenado REAL, estatus_didi TEXT, recordatorios INTEGER DEFAULT 0, ultimo_recordatorio REAL);
CREATE TABLE IF NOT EXISTS induccion (
  id INTEGER PRIMARY KEY AUTOINCREMENT, tel TEXT, nombre TEXT, preferencia TEXT, creado REAL);
CREATE TABLE IF NOT EXISTS pausas (tel TEXT PRIMARY KEY, hasta REAL, motivo TEXT);
-- Número completo de WhatsApp cuando no es de México (por ejemplo, +1 de Estados Unidos)
CREATE TABLE IF NOT EXISTS wa_numeros (tel TEXT PRIMARY KEY, wa TEXT NOT NULL);
-- Mensajes a Jesús que Meta no entregó (por ejemplo, fuera de la ventana de 24 h sin plantilla aprobada)
CREATE TABLE IF NOT EXISTS avisos_fallidos (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, codigo TEXT, detalle TEXT);
CREATE TABLE IF NOT EXISTS escalamientos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, tel TEXT, motivo TEXT, creado REAL, atendido INTEGER DEFAULT 0);
-- Conductores tal como vienen del reporte de DiDi (sin CURP)
CREATE TABLE IF NOT EXISTS conductores (
  tel TEXT PRIMARY KEY, id_didi TEXT, nombre TEXT, origen TEXT, estatus TEXT,
  alta TEXT, ultimo_viaje TEXT, actualizado TEXT);
-- Viajes por semana de reporte: el mes se arma sumando semanas
CREATE TABLE IF NOT EXISTS viajes_semana (
  tel TEXT, corte TEXT, viajes INTEGER, horas REAL, PRIMARY KEY (tel, corte));
"""


@contextmanager
def conexion():
    con = sqlite3.connect(CFG.db_path)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def iniciar():
    with conexion() as con:
        con.executescript(ESQUEMA)


# ---------- historial ----------
def guardar_mensaje(tel: str, rol: str, contenido: str):
    with conexion() as con:
        con.execute("INSERT INTO mensajes(tel, rol, contenido, ts) VALUES (?,?,?,?)", (tel, rol, contenido, time.time()))


def historial(tel: str, limite: int) -> list[dict]:
    with conexion() as con:
        filas = con.execute("SELECT rol, contenido FROM mensajes WHERE tel=? ORDER BY id DESC LIMIT ?", (tel, limite)).fetchall()
    return [{"role": f["rol"], "content": f["contenido"]} for f in reversed(filas)]


def ya_procesado(wa_id: str) -> bool:
    """Evita contestar dos veces si Meta reenvía el mismo mensaje."""
    with conexion() as con:
        try:
            con.execute("INSERT INTO procesados(wa_id, ts) VALUES (?,?)", (wa_id, time.time()))
            return False
        except sqlite3.IntegrityError:
            return True


# ---------- números de WhatsApp que no son de México ----------
def guardar_wa(wa: str):
    """Guarda el número completo (con lada de país) si no es de México, para poder contestarle."""
    d = "".join(c for c in str(wa) if c.isdigit())
    if len(d) > 10 and not d.startswith("52"):
        with conexion() as con:
            con.execute("INSERT OR REPLACE INTO wa_numeros(tel, wa) VALUES (?,?)", (d[-10:], d))


def wa_de(tel: str) -> str | None:
    try:
        with conexion() as con:
            f = con.execute("SELECT wa FROM wa_numeros WHERE tel=?", (tel[-10:],)).fetchone()
        return f["wa"] if f else None
    except sqlite3.Error:
        return None


# ---------- pausas (cuando Jesús toma la conversación) ----------
def pausar(tel: str, horas: int, motivo: str):
    with conexion() as con:
        con.execute("INSERT OR REPLACE INTO pausas(tel, hasta, motivo) VALUES (?,?,?)", (tel, time.time() + horas * 3600, motivo))


def en_pausa(tel: str) -> bool:
    with conexion() as con:
        f = con.execute("SELECT hasta FROM pausas WHERE tel=?", (tel,)).fetchone()
    return bool(f and f["hasta"] > time.time())


def reanudar(tel: str):
    with conexion() as con:
        con.execute("DELETE FROM pausas WHERE tel=?", (tel,))
