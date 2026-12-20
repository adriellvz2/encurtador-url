"""Modelos do banco: usuários, links encurtados e cliques.

Datas/horas são gravadas em UTC (sem timezone no banco, por simplicidade
e portabilidade entre SQLite e Postgres) — ver `utcnow`.
"""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    """Agora em UTC, sem tzinfo (convenção do projeto para o banco)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    links: Mapped[list["Link"]] = relationship(back_populates="owner")


class Link(Base):
    __tablename__ = "links"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True
    )
    # Código curto (gerado ou alias personalizado). Único no banco:
    # é ele que aparece na URL pública /{code}.
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    original_url: Mapped[str] = mapped_column(String(2048))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    owner: Mapped[User] = relationship(back_populates="links")
    clicks: Mapped[list["Click"]] = relationship(
        back_populates="link", cascade="all, delete-orphan"
    )

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= utcnow()


class Click(Base):
    """Um acesso ao link curto.

    Privacidade: NÃO guardamos o IP de quem clicou. Só o instante (UTC),
    o user-agent e o referrer, truncados — o suficiente para as
    estatísticas, sem rastrear a pessoa.
    """

    __tablename__ = "clicks"

    id: Mapped[int] = mapped_column(primary_key=True)
    link_id: Mapped[int] = mapped_column(
        ForeignKey("links.id"), index=True
    )
    clicked_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, index=True
    )
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    referrer: Mapped[str | None] = mapped_column(String(500), nullable=True)

    link: Mapped[Link] = relationship(back_populates="clicks")
