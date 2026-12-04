"""Conversão central dos erros de domínio em respostas HTTP."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.shared.erros import (
    AcessoNegado,
    ConflitoDeEstado,
    ErroDominio,
    NaoAutenticado,
    RecursoNaoEncontrado,
    RegraViolada,
    ServicoExternoIndisponivel,
)

STATUS_POR_ERRO: tuple[tuple[type[ErroDominio], int], ...] = (
    (RecursoNaoEncontrado, 404),
    (ConflitoDeEstado, 409),
    (AcessoNegado, 403),
    (NaoAutenticado, 401),
    (RegraViolada, 422),
    (ServicoExternoIndisponivel, 503),
)


def status_http(erro: ErroDominio) -> int:
    for tipo, status in STATUS_POR_ERRO:
        if isinstance(erro, tipo):
            return status
    return 400


async def _tratar_erro_dominio(_request: Request, erro: Exception) -> JSONResponse:
    assert isinstance(erro, ErroDominio)
    return JSONResponse(status_code=status_http(erro), content={"detail": str(erro)})


def registrar_tratamento_de_erros(app: FastAPI) -> None:
    app.add_exception_handler(ErroDominio, _tratar_erro_dominio)
