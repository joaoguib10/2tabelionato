"""Configuração do Gemini e como ele aparece para o usuário e no histórico."""

from dataclasses import dataclass

from app.consulta.domain.valores import DescricaoProvedor


@dataclass(frozen=True)
class ConfiguracaoGemini:
    habilitado: bool
    nivel_gratuito_confirmado: bool
    chave: str
    modelo: str
    timeout_segundos: int


def descricao_gemini(modelo: str) -> DescricaoProvedor:
    # Rótulos já gravados no histórico; mudar quebra a comparação com registros antigos.
    return DescricaoProvedor(
        nome="Gemini",
        modelo=modelo,
        provedor_sintese="Gemini API",
        provedor_arquivos="Gemini File Search",
        metodo_sintese=(
            "busca_textual_local_com_sintese_gemini_e_citacao_local_validada"
        ),
        metodo_arquivos="busca_base_institucional_file_search_com_citacao_local_validada",
    )
