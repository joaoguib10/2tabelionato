"""Tradução da resposta do Gemini para o formato neutro usado pela validação local."""

from collections.abc import Iterator
from typing import Any

from app.consulta.infrastructure.repositories.fontes_externas import CitacaoRemota

# JSON devolvido pelo SDK: estrutura dinâmica, definida pelo fornecedor.
DadosInteracao = dict[str, Any]


def dados_da_interacao(interacao: Any) -> DadosInteracao:
    if hasattr(interacao, "model_dump"):
        return interacao.model_dump(mode="json", by_alias=False)
    return interacao if isinstance(interacao, dict) else {}


def _blocos_de_texto(dados: DadosInteracao) -> Iterator[dict[str, Any]]:
    for etapa in dados.get("steps") or []:
        if etapa.get("type") != "model_output":
            continue
        for bloco in etapa.get("content") or []:
            if bloco.get("type") == "text":
                yield bloco


def texto_e_citacoes(dados: DadosInteracao) -> tuple[str, list[CitacaoRemota]]:
    """Texto final e as citações de arquivo, na ordem em que o Gemini as devolveu."""
    texto = str(dados.get("output_text") or "").strip()
    citacoes: list[CitacaoRemota] = []
    for bloco in _blocos_de_texto(dados):
        texto = texto or str(bloco.get("text") or "").strip()
        for anotacao in bloco.get("annotations") or []:
            if anotacao.get("type") != "file_citation":
                continue
            citacoes.append(
                CitacaoRemota(
                    arquivo=str(anotacao.get("file_name") or ""),
                    documento_uri=str(anotacao.get("document_uri") or ""),
                    trecho=str(anotacao.get("source") or "").strip(),
                    texto_resposta=texto,
                )
            )
    return texto, citacoes
