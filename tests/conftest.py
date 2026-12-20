"""Fixtures dos testes: banco SQLite isolado e cliente HTTP."""

import os

# Precisa vir antes de importar a aplicação: aponta o banco e o segredo
# para valores exclusivos de teste.
os.environ.setdefault("DATABASE_URL", "sqlite:///./test-encurtador.db")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.ratelimit import reset_rate_limit

# Banco em memória, compartilhado entre conexões do mesmo teste.
engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    reset_rate_limit()
    with TestClient(app) as test_client:
        yield test_client


def _register_and_login(client, name, email):
    client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": "senha-segura-123"},
    )
    response = client.post(
        "/auth/login",
        json={"email": email, "password": "senha-segura-123"},
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def auth_headers(client):
    """Registra um usuário, faz login e devolve o header Authorization."""
    return _register_and_login(client, "Adriel Teste", "adriel@example.com")


@pytest.fixture()
def other_auth_headers(client):
    """Um segundo usuário, para testar o isolamento entre contas."""
    return _register_and_login(client, "Outra Pessoa", "outra@example.com")
