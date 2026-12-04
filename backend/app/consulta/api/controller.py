"""Rotas HTTP da Consulta: POST /api/consultar e POST /api/consultar/stream."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse

from app.auth import get_current_user
from app.consulta.api.dependencies import (
    ExecutorIsolado,
    executor_isolado,
    realizar_consulta,
)
from app.consulta.api.schemas import (
    ConsultaRequest,
    ConsultaResponse,
    entrada_de,
    resposta_de,
)
from app.consulta.application.use_cases.realizar_consulta import RealizarConsulta
from app.models import Usuario
from app.shared.erros import ErroDominio

router = APIRouter(prefix="/api/consultar", tags=["Consulta"])
logger = logging.getLogger(__name__)

INTERVALO_SINAL_SEGUNDOS = 10
MENSAGEM_FALHA_STREAM = "Não foi possível concluir a consulta. Tente novamente."


@router.post("", response_model=ConsultaResponse)
def consultar(
    dados: ConsultaRequest,
    usuario_atual: Usuario = Depends(get_current_user),
    caso_de_uso: RealizarConsulta = Depends(realizar_consulta),
) -> ConsultaResponse:
    return resposta_de(caso_de_uso.executar(entrada_de(dados, usuario_atual.id)))


@router.post("/stream")
async def consultar_stream(
    dados: ConsultaRequest,
    usuario_atual: Usuario = Depends(get_current_user),
    executar: ExecutorIsolado = Depends(executor_isolado),
) -> StreamingResponse:
    entrada = entrada_de(dados, usuario_atual.id)
    return StreamingResponse(
        _eventos(lambda: resposta_de(executar(entrada))),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


async def _eventos(executar: Callable[[], ConsultaResponse]) -> AsyncIterator[str]:
    """Mantém a conexão viva com comentários SSE e entrega um único evento final."""
    tarefa = asyncio.create_task(asyncio.to_thread(executar))
    yield ": consulta recebida\n\n"
    try:
        while True:
            concluidas, _ = await asyncio.wait(
                {tarefa}, timeout=INTERVALO_SINAL_SEGUNDOS
            )
            if concluidas:
                break
            yield ": processamento em andamento\n\n"
        payload = {"type": "result", "result": jsonable_encoder(await tarefa)}
    except ErroDominio as erro:
        payload = {"type": "error", "message": str(erro)}
    except Exception:
        logger.exception("Falha ao concluir consulta em fluxo")
        payload = {"type": "error", "message": MENSAGEM_FALHA_STREAM}
    yield f"data: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\n\n"
