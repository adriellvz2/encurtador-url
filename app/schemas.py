"""Schemas de entrada/saída da API (Pydantic)."""

import re
from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

# Alias personalizado: 3 a 30 caracteres, letras/números/hífen/underscore.
ALIAS_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,30}$")

# Palavras que não podem virar código curto, porque colidem com rotas
# da própria aplicação (ou são confusas demais).
RESERVED_CODES = {
    "api", "docs", "redoc", "openapi.json", "health", "auth", "links",
    "static", "me", "login", "register", "admin", "favicon.ico",
}


def validate_destination_url(value: str) -> str:
    """Só aceita http/https com host — nada de javascript:, data:, file:."""
    url = value.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(
            "Informe uma URL válida começando com http:// ou https://."
        )
    return url


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    created_at: datetime


class LinkCreate(BaseModel):
    url: str = Field(max_length=2048)
    custom_alias: str | None = None
    # Expiração opcional: daqui a quantos dias o link para de funcionar.
    expires_in_days: int | None = Field(default=None, ge=1, le=365)

    @field_validator("url")
    @classmethod
    def check_url(cls, value: str) -> str:
        return validate_destination_url(value)

    @field_validator("custom_alias")
    @classmethod
    def check_alias(cls, value: str | None) -> str | None:
        if value is None:
            return None
        alias = value.strip()
        if not ALIAS_PATTERN.match(alias):
            raise ValueError(
                "O alias deve ter de 3 a 30 caracteres: letras, números, "
                "hífen ou underscore."
            )
        if alias.lower() in RESERVED_CODES:
            raise ValueError("Este alias é reservado, escolha outro.")
        return alias


class LinkUpdate(BaseModel):
    """PATCH parcial: ativar/desativar e/ou trocar o destino."""

    is_active: bool | None = None
    url: str | None = Field(default=None, max_length=2048)

    @field_validator("url")
    @classmethod
    def check_url(cls, value: str | None) -> str | None:
        return None if value is None else validate_destination_url(value)


class LinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    short_url: str
    original_url: str
    is_active: bool
    expires_at: datetime | None
    created_at: datetime
    total_clicks: int = 0


class DailyClicks(BaseModel):
    date: str  # YYYY-MM-DD (UTC)
    clicks: int


class LinkStats(BaseModel):
    link_id: int
    code: str
    total_clicks: int
    clicks_today: int
    last_click_at: datetime | None
    daily: list[DailyClicks]
