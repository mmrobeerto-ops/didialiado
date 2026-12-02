"""Muro "Nuestro equipo": los choferes que ya manejan con nosotros suben su foto y un comentario.

- Solo se aceptan celulares que aparecen en el reporte de DiDi (tabla conductores).
- Cada foto se revisa antes de publicarse (estado pendiente → aprobado / rechazado).
- En la página solo se muestra nombre + inicial, la foto, el comentario y los viajes de la última semana.
  Nunca el teléfono ni la CURP.
- La foto se recorta a cuadro de 600 px y se vuelve a guardar como JPG, lo que borra los datos EXIF (ubicación GPS, etc.).
"""
import io
import os
import time
import uuid

from fastapi import APIRouter, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError

from . import db
from .config import CFG

router = APIRouter()
MAX_BYTES = 8 * 1024 * 1024
LADO = 600
_ULTIMOS: dict[str, float] = {}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS equipo (
  tel TEXT PRIMARY KEY, comentario TEXT NOT NULL, foto TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'pendiente', creado REAL, actualizado REAL);
"""


def carpeta_fotos() -> str:
    ruta = os.getenv("FOTOS_DIR") or os.path.join(os.path.dirname(os.path.abspath(CFG.db_path)), "fotos_equipo")
    os.makedirs(ruta, exist_ok=True)
    return ruta


def iniciar():
    with db.conexion() as con:
        con.executescript(ESQUEMA)


def nombre_corto(nombre: str | None) -> str:
    """'Jorge Castañeda López' → 'Jorge C.'"""
    partes = (nombre or "").split()
    if not partes:
        return "Conductor"
    return partes[0].capitalize() + (f" {partes[1][0].upper()}." if len(partes) > 1 else "")


def _procesar_foto(datos: bytes) -> bytes:
    try:
        img = Image.open(io.BytesIO(datos))
        img = ImageOps.exif_transpose(img)  # respeta la orientación del celular
        img = ImageOps.fit(img.convert("RGB"), (LADO, LADO), Image.LANCZOS)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, "La foto no es una imagen válida")
    salida = io.BytesIO()
    img.save(salida, "JPEG", quality=85, optimize=True)  # sin EXIF
    return salida.getvalue()


def _admin(key: str | None):
    clave = os.getenv("ADMIN_KEY", "")
    if not clave or key != clave:
        raise HTTPException(401, "Clave de administrador inválida")


def _viajes_ultima_semana(con, tel: str) -> tuple[int | None, str | None]:
    f = con.execute("SELECT viajes, corte FROM viajes_semana WHERE tel=? ORDER BY corte DESC LIMIT 1", (tel,)).fetchone()
    return (f["viajes"], f["corte"]) if f else (None, None)


# ---------- público ----------
@router.post("/api/equipo")
async def enviar(request: Request, tel: str = Form(...), comentario: str = Form(...), acepto: str = Form(""),
                 foto: UploadFile = File(...)):
    tel = "".join(c for c in tel if c.isdigit())[-10:]
    comentario = " ".join(comentario.split())
    if len(tel) != 10:
        raise HTTPException(422, "Escribe tu celular a 10 dígitos")
    if not 3 <= len(comentario) <= 280:
        raise HTTPException(422, "El comentario debe tener entre 3 y 280 letras")
    if acepto.lower() not in {"1", "true", "on", "si", "sí"}:
        raise HTTPException(422, "Necesitamos tu permiso para publicar tu foto")
    ip = request.client.host if request.client else "?"
    if time.time() - _ULTIMOS.get(ip, 0) < 20:
        raise HTTPException(429, "Espera unos segundos e inténtalo de nuevo")
    with db.conexion() as con:
        cond = con.execute("SELECT nombre FROM conductores WHERE tel=?", (tel,)).fetchone()
    if not cond:
        raise HTTPException(404, "No encontramos ese celular en el equipo. Usa el número con el que manejas en DiDi "
                                 "o escríbenos por WhatsApp.")
    datos = await foto.read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise HTTPException(413, "La foto pesa demasiado (máximo 8 MB)")
    jpg = _procesar_foto(datos)
    _ULTIMOS[ip] = time.time()

    archivo = uuid.uuid4().hex + ".jpg"
    with open(os.path.join(carpeta_fotos(), archivo), "wb") as f:
        f.write(jpg)
    ahora = time.time()
    with db.conexion() as con:
        anterior = con.execute("SELECT foto FROM equipo WHERE tel=?", (tel,)).fetchone()
        con.execute("""INSERT INTO equipo(tel, comentario, foto, estado, creado, actualizado) VALUES (?,?,?,'pendiente',?,?)
                       ON CONFLICT(tel) DO UPDATE SET comentario=excluded.comentario, foto=excluded.foto,
                       estado='pendiente', actualizado=excluded.actualizado""", (tel, comentario, archivo, ahora, ahora))
    if anterior:
        _borrar_foto(anterior["foto"])
    return {"ok": True, "nombre": nombre_corto(cond["nombre"])}


@router.get("/api/equipo")
def muro():
    with db.conexion() as con:
        filas = con.execute("""SELECT e.tel, e.comentario, e.foto, c.nombre FROM equipo e
                               JOIN conductores c ON c.tel=e.tel WHERE e.estado='aprobado'""").fetchall()
        salida = []
        for f in filas:
            viajes, corte = _viajes_ultima_semana(con, f["tel"])
            salida.append({"nombre": nombre_corto(f["nombre"]), "comentario": f["comentario"],
                           "foto": "/api/equipo/foto/" + f["foto"], "viajes": viajes, "corte": corte})
    salida.sort(key=lambda x: x["viajes"] or 0, reverse=True)
    return salida


@router.get("/api/equipo/foto/{archivo}")
def foto_publica(archivo: str):
    with db.conexion() as con:
        ok = con.execute("SELECT 1 FROM equipo WHERE foto=? AND estado='aprobado'", (archivo,)).fetchone()
    if not ok:
        raise HTTPException(404, "No encontrada")
    return FileResponse(os.path.join(carpeta_fotos(), archivo), media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=86400"})


# ---------- administración ----------
@router.get("/admin/equipo")
def lista_admin(x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    with db.conexion() as con:
        filas = con.execute("""SELECT e.*, c.nombre FROM equipo e LEFT JOIN conductores c ON c.tel=e.tel
                               ORDER BY CASE e.estado WHEN 'pendiente' THEN 0 ELSE 1 END, e.actualizado DESC""").fetchall()
        salida = []
        for f in filas:
            viajes, corte = _viajes_ultima_semana(con, f["tel"])
            salida.append({**dict(f), "publico": nombre_corto(f["nombre"]), "viajes": viajes, "corte": corte})
    return salida


@router.get("/admin/equipo/foto/{tel}")
def foto_admin(tel: str, x_admin_key: str | None = Header(default=None)):
    _admin(x_admin_key)
    with db.conexion() as con:
        f = con.execute("SELECT foto FROM equipo WHERE tel=?", (tel[-10:],)).fetchone()
    if not f:
        raise HTTPException(404, "No encontrada")
    return FileResponse(os.path.join(carpeta_fotos(), f["foto"]), media_type="image/jpeg")


@router.post("/admin/equipo/{tel}/{accion}")
def revisar(tel: str, accion: str, x_admin_key: str | None = Header(default=None)):
    """accion: aprobar | rechazar | borrar"""
    _admin(x_admin_key)
    tel = tel[-10:]
    with db.conexion() as con:
        f = con.execute("SELECT foto FROM equipo WHERE tel=?", (tel,)).fetchone()
        if not f:
            raise HTTPException(404, "No encontrado")
        if accion == "borrar":
            con.execute("DELETE FROM equipo WHERE tel=?", (tel,))
        elif accion in {"aprobar", "rechazar"}:
            con.execute("UPDATE equipo SET estado=?, actualizado=? WHERE tel=?",
                        ("aprobado" if accion == "aprobar" else "rechazado", time.time(), tel))
        else:
            raise HTTPException(400, "Acción inválida")
    if accion == "borrar":
        _borrar_foto(f["foto"])
    return {"ok": True}


def _borrar_foto(archivo: str):
    try:
        os.remove(os.path.join(carpeta_fotos(), archivo))
    except FileNotFoundError:
        pass
