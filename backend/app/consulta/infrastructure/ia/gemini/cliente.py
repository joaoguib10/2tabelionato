"""Fronteira com o SDK do Gemini: criação do cliente."""

from typing import Any

from google import genai
from google.genai import types

from app.consulta.infrastructure.ia.gemini.configuracao import ConfiguracaoGemini


def cliente_real(configuracao: ConfiguracaoGemini) -> Any:
    # O SDK não publica um tipo estável para o cliente usado aqui (interactions).
    return genai.Client(
        api_key=configuracao.chave,
        http_options=types.HttpOptions(timeout=configuracao.timeout_segundos * 1000),
    )
