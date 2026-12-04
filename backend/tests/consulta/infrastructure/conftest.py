"""Acervo institucional fictício, já liberado e sincronizado com o File Search."""

from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from app.consulta.domain.servicos.evidencias import hash_fonte
from app.models import (
    ConsultaHistorico,
    ConsultaRevisao,
    Documento,
    DocumentoChunk,
    DocumentoPagina,
    IAExternaFonte,
    IAExternaStore,
)

TEXTO_PAGINA = (
    "Art. 10. Na compra e venda de imóvel, a matrícula atualizada deve ser "
    "apresentada para confirmar a titularidade do vendedor. Art. 11. A certidão de "
    "ônus reais deve ter sido expedida há no máximo trinta dias."
)
RESPOSTA_REVISADA = (
    "Em compra e venda, confira sempre a matrícula atualizada e a certidão de "
    "ônus reais recente."
)


@dataclass
class Acervo:
    documento: Documento
    chunk_art10: DocumentoChunk
    fonte_documento: IAExternaFonte
    fonte_revisao: IAExternaFonte


@pytest.fixture()
def acervo(db, usuario_factory) -> Acervo:
    admin = usuario_factory("admin-acervo", role="ADMIN")
    agora = datetime.now(UTC)
    documento = Documento(
        titulo="Código de Normas sintético",
        tipo="NORMA",
        situacao="APROVADO",
        nome_arquivo="normas.txt",
        caminho_arquivo="somente-teste",
        criado_por=admin.id,
        ativo=True,
        status="PRONTO",
        situacao_extracao="PROCESSADO_COMPLETO",
        status_seguranca="LIBERADO",
        liberacao_externa="PUBLICO",
        versao="2",
        aprovado_em=agora,
    )
    db.add(documento)
    db.flush()
    db.add(DocumentoPagina(documento_id=documento.id, pagina=3, conteudo=TEXTO_PAGINA))
    art10 = DocumentoChunk(
        documento_id=documento.id,
        pagina=3,
        posicao=1,
        artigo="Art. 10",
        artigo_confirmado=True,
        conteudo=TEXTO_PAGINA.split(" Art. 11.")[0],
    )
    art11 = DocumentoChunk(
        documento_id=documento.id,
        pagina=3,
        posicao=2,
        artigo="Art. 11",
        artigo_confirmado=True,
        conteudo="Art. 11." + TEXTO_PAGINA.split(" Art. 11.")[1],
    )
    db.add_all([art10, art11])
    consulta = ConsultaHistorico(usuario_id=admin.id, pergunta="Anterior", resposta="r")
    db.add(consulta)
    db.flush()
    revisao = ConsultaRevisao(
        consulta_id=consulta.id, status="RESPONDIDA", resposta_humana=RESPOSTA_REVISADA
    )
    db.add(revisao)
    db.flush()
    metadado = "|".join((str(documento.id), "2", "NORMA", "3"))
    fonte_documento = IAExternaFonte(
        escopo="INSTITUCIONAL",
        tipo_fonte="DOCUMENTO",
        fonte_local_id=str(documento.id),
        documento_id=documento.id,
        pagina=3,
        tier="DOCUMENTOS",
        versao_hash=hash_fonte(TEXTO_PAGINA, metadado),
        nome_remoto="files/doc-1",
        documento_remoto="docs/doc-1",
        status="INDEXADO",
        classificacao="PUBLICO",
        liberado_por=admin.id,
        liberado_em=agora,
        localizacao="Página 3",
    )
    fonte_revisao = IAExternaFonte(
        escopo="INSTITUCIONAL",
        tipo_fonte="REVISAO",
        fonte_local_id=str(revisao.id),
        revisao_id=revisao.id,
        tier="REVISAO",
        versao_hash=hash_fonte(RESPOSTA_REVISADA, f"revisao:{revisao.id}"),
        nome_remoto="files/rev-1",
        status="INDEXADO",
        classificacao="SINTETICO",
        liberado_por=admin.id,
        liberado_em=agora,
    )
    db.add_all([fonte_documento, fonte_revisao])
    db.add(
        IAExternaStore(
            escopo="INSTITUCIONAL",
            caso_id="global",
            status="ATIVO",
            nome_remoto="stores/institucional",
        )
    )
    db.commit()
    return Acervo(documento, art10, fonte_documento, fonte_revisao)
