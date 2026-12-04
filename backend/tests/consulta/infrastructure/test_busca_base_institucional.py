"""Busca textual local dos trechos liberados (SQLite da suíte)."""

from app.consulta.infrastructure.repositories.busca_base_institucional import (
    SqlAlchemyBuscaBaseInstitucional,
)


def test_busca_encontra_trecho_liberado_pelo_assunto(db, acervo):
    fontes = SqlAlchemyBuscaBaseInstitucional(db).buscar(
        "titularidade vendedor matrícula", 6
    )

    assert [fonte["chunk_id"] for fonte in fontes] == [str(acervo.chunk_art10.id)]
    assert fontes[0]["natureza_fonte"] == "Norma institucional"


def test_busca_sem_assunto_identificavel_nao_devolve_fontes(db, acervo):
    assert SqlAlchemyBuscaBaseInstitucional(db).buscar("documentos", 6) == []


def test_documento_nao_liberado_externamente_nao_e_recuperado(db, acervo):
    acervo.documento.liberacao_externa = "LOCAL_ONLY"
    db.commit()

    assert (
        SqlAlchemyBuscaBaseInstitucional(db).buscar(
            "titularidade vendedor matrícula", 6
        )
        == []
    )
