"""Configuração do banco de dados (SQLAlchemy).

A URL vem da variável de ambiente DATABASE_URL. Sem ela, usa SQLite
local — prático para desenvolvimento e testes. No docker-compose e no
deploy (Vercel + Neon), DATABASE_URL aponta para o Postgres.
"""

import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./sistema_encurtador.db")

# A connection string do Neon (e a do docker-compose) vem como
# postgresql://..., mas o driver instalado é o psycopg2: sem o sufixo
# +psycopg2, o SQLAlchemy procuraria o psycopg (v3) e a aplicação não
# subiria. Normalizar aqui permite colar a string como ela vem.
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg2://" + DATABASE_URL.removeprefix(
        "postgresql://"
    )
elif DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql+psycopg2://" + DATABASE_URL.removeprefix(
        "postgres://"
    )

_is_sqlite = DATABASE_URL.startswith("sqlite")
_connect_args = {"check_same_thread": False} if _is_sqlite else {}

# No deploy serverless (Vercel) com o Postgres do Neon, a instância pode
# ficar ociosa e o banco hiberna: conexões guardadas no pool podem estar
# mortas quando a próxima requisição chega. pool_pre_ping testa a conexão
# antes de usar (e reconecta se preciso) e pool_recycle descarta conexões
# velhas — sem isso, o primeiro acesso depois da hibernação falharia.
_engine_kwargs = (
    {}
    if _is_sqlite
    else {"pool_pre_ping": True, "pool_recycle": 300}
)

engine = create_engine(DATABASE_URL, connect_args=_connect_args, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    """Dependência do FastAPI: abre uma sessão por requisição."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
