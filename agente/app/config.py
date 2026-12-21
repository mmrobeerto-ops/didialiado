"""Configuración leída de variables de entorno (.env)."""
import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv es opcional
    pass


def _bool(v: str | None, default: bool = False) -> bool:
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "si", "sí", "yes"}


@dataclass(frozen=True)
class Config:
    # WhatsApp
    wa_provider: str = os.getenv("WA_PROVIDER", "meta")          # "meta" (Cloud API directo) o "360dialog"
    wa_token: str = os.getenv("WA_TOKEN", "")                    # token de Meta o API key de 360dialog
    wa_phone_number_id: str = os.getenv("WA_PHONE_NUMBER_ID", "")  # solo Meta
    wa_verify_token: str = os.getenv("WA_VERIFY_TOKEN", "cambia-esto")
    wa_app_secret: str = os.getenv("WA_APP_SECRET", "")          # para validar la firma de Meta
    graph_version: str = os.getenv("GRAPH_VERSION", "v21.0")

    # Agente
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    model: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    mock_llm: bool = _bool(os.getenv("MOCK_LLM"), False)         # pruebas sin gastar API
    historial_max: int = int(os.getenv("HISTORIAL_MAX", "20"))   # mensajes que recuerda por chat

    # Negocio
    registro_url: str = os.getenv("REGISTRO_URL", "https://d.didiglobal.com/jesus")
    plantilla_seguimiento: str = os.getenv("WA_PLANTILLA_SEGUIMIENTO", "")  # plantilla aprobada por Meta
    plantilla_aviso: str = os.getenv("WA_PLANTILLA_AVISO", "")            # plantilla aprobada para avisar a Jesús fuera de 24 h
    plantilla_avance: str = os.getenv("WA_PLANTILLA_AVANCE", "")          # plantilla aprobada: avance hacia el premio
    asesor_tel: str = os.getenv("ASESOR_TEL", "")                # celular personal de Jesús para avisos (opcional)
    horas_pausa: int = int(os.getenv("HORAS_PAUSA", "12"))       # horas sin responder tras pasar con asesor
    aviso_nuevo_cliente: bool = os.getenv("AVISO_NUEVO_CLIENTE", "1") == "1"  # avisar a Jesús cuando Gaxi empieza a atender a alguien
    horas_nueva_platica: int = int(os.getenv("HORAS_NUEVA_PLATICA", "12"))  # silencio que cuenta como plática nueva
    plantilla_cliente: str = os.getenv("WA_PLANTILLA_CLIENTE", "")         # plantilla aprobada para ese aviso (opcional)
    db_path: str = os.getenv("DB_PATH", "zona_este.db")
    tz: str = os.getenv("TZ_NEGOCIO", "America/Tijuana")


CFG = Config()
