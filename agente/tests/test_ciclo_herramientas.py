"""Simula respuestas de la API de Claude (sin red) para validar el ciclo de herramientas."""
import os
os.environ["MOCK_LLM"] = "0"
os.environ.setdefault("DB_PATH", "/tmp/prueba_ciclo.db")
from anthropic.types import Message, TextBlock, ToolUseBlock, Usage  # noqa: E402
from app import agente, db, config  # noqa: E402


class FakeMessages:
    def __init__(self):
        self.llamadas = []

    def create(self, **kw):
        self.llamadas.append(kw)
        u = Usage(input_tokens=1, output_tokens=1)
        if len(self.llamadas) == 1:
            return Message(id="m1", type="message", role="assistant", model="x", stop_reason="tool_use", usage=u,
                           content=[TextBlock(type="text", text="Va, te registro."),
                                    ToolUseBlock(type="tool_use", id="t1", name="registrar_interesado",
                                                 input={"nombre": "Ana", "zona": "Rosarito", "tiene_auto": "Sí"})])
        return Message(id="m2", type="message", role="assistant", model="x", stop_reason="end_turn", usage=u,
                       content=[TextBlock(type="text", text="¡Listo, Ana! Ya quedaste registrada.")])


class FakeClient:
    def __init__(self):
        self.messages = FakeMessages()


def test_ciclo(monkeypatch):
    object.__setattr__(config.CFG, "mock_llm", False)
    db.iniciar()
    fc = FakeClient()
    monkeypatch.setattr(agente, "_cliente", lambda: fc)
    r = agente.responder("6641230000", "Hola, soy Ana de Rosarito y tengo carro")
    assert r == "¡Listo, Ana! Ya quedaste registrada."
    segunda = fc.messages.llamadas[1]["messages"]
    assert segunda[-1]["content"][0]["type"] == "tool_result"
    assert segunda[-2]["role"] == "assistant"
    with db.conexion() as con:
        assert con.execute("SELECT zona FROM interesados WHERE tel='6641230000'").fetchone()["zona"] == "Rosarito"
    assert "{fecha_hoy}" not in fc.messages.llamadas[0]["system"]
