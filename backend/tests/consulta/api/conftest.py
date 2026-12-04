"""App de teste com o router novo da Consulta.

O router novo ainda não está registrado em main.py: a rota em produção continua a
legada até a migração ser aprovada. O app de teste contém só o código novo.
"""

import pytest
from app.consulta.api.controller import router as consulta_router
from app.dependencies import get_db
from app.shared.http_erros import registrar_tratamento_de_erros
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture()
def client(testing_session_factory):
    app = FastAPI()
    registrar_tratamento_de_erros(app)
    app.include_router(consulta_router)

    def override_db():
        session = testing_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
