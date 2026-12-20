"""Rotas de links: CRUD do dono, estatísticas e redirect público."""

import secrets
import string
from datetime import datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Click, Link, User, utcnow
from app.ratelimit import check_rate_limit
from app.schemas import DailyClicks, LinkCreate, LinkOut, LinkStats, LinkUpdate
from app.security import get_current_user

router = APIRouter(prefix="/links", tags=["links"])

# Base62: letras minúsculas, maiúsculas e dígitos. 7 caracteres dão
# 62^7 ≈ 3,5 trilhões de combinações — colisão é rara, e mesmo assim
# a gente tenta de novo se acontecer (a unicidade é garantida no banco).
_CODE_ALPHABET = string.ascii_letters + string.digits
_CODE_LENGTH = 7
_CODE_ATTEMPTS = 10


def _generate_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH))


def _to_out(request: Request, link: Link, total_clicks: int) -> LinkOut:
    return LinkOut(
        id=link.id,
        code=link.code,
        short_url=str(request.base_url) + link.code,
        original_url=link.original_url,
        is_active=link.is_active,
        expires_at=link.expires_at,
        created_at=link.created_at,
        total_clicks=total_clicks,
    )


def _click_counts(db: Session, link_ids: list[int]) -> dict[int, int]:
    if not link_ids:
        return {}
    rows = db.execute(
        select(Click.link_id, func.count(Click.id))
        .where(Click.link_id.in_(link_ids))
        .group_by(Click.link_id)
    ).all()
    return {link_id: count for link_id, count in rows}


def _get_owned_link(db: Session, link_id: int, user: User) -> Link:
    """Link do usuário ou 404 (não vaza existência de link alheio)."""
    link = db.scalar(
        select(Link).where(Link.id == link_id, Link.owner_id == user.id)
    )
    if link is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link não encontrado.",
        )
    return link


@router.post("", response_model=LinkOut, status_code=status.HTTP_201_CREATED)
def create_link(
    payload: LinkCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LinkOut:
    if not check_rate_limit(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitos links criados em pouco tempo. Aguarde um minuto.",
        )

    expires_at = (
        utcnow() + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days
        else None
    )

    if payload.custom_alias:
        code = payload.custom_alias
        taken = db.scalar(select(Link.id).where(Link.code == code))
        if taken is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Este alias já está em uso, escolha outro.",
            )
        link = Link(
            owner_id=current_user.id,
            code=code,
            original_url=payload.url,
            expires_at=expires_at,
        )
        db.add(link)
        try:
            db.commit()
        except IntegrityError:  # corrida: alguém pegou o alias no meio
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Este alias já está em uso, escolha outro.",
            ) from None
    else:
        link = None
        for _ in range(_CODE_ATTEMPTS):
            candidate = _generate_code()
            if db.scalar(select(Link.id).where(Link.code == candidate)):
                continue
            link = Link(
                owner_id=current_user.id,
                code=candidate,
                original_url=payload.url,
                expires_at=expires_at,
            )
            db.add(link)
            try:
                db.commit()
                break
            except IntegrityError:  # colisão rara: tenta outro código
                db.rollback()
                link = None
        if link is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Não foi possível gerar um código agora. Tente de novo.",
            )

    db.refresh(link)
    return _to_out(request, link, total_clicks=0)


@router.get("", response_model=list[LinkOut])
def list_links(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[LinkOut]:
    links = db.scalars(
        select(Link)
        .where(Link.owner_id == current_user.id)
        .order_by(Link.created_at.desc(), Link.id.desc())
    ).all()
    counts = _click_counts(db, [link.id for link in links])
    return [_to_out(request, link, counts.get(link.id, 0)) for link in links]


@router.get("/{link_id}", response_model=LinkOut)
def get_link(
    link_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LinkOut:
    link = _get_owned_link(db, link_id, current_user)
    counts = _click_counts(db, [link.id])
    return _to_out(request, link, counts.get(link.id, 0))


@router.patch("/{link_id}", response_model=LinkOut)
def update_link(
    link_id: int,
    payload: LinkUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LinkOut:
    link = _get_owned_link(db, link_id, current_user)
    if payload.is_active is None and payload.url is None:
        raise HTTPException(
            status_code=422,
            detail="Informe is_active e/ou url para atualizar.",
        )
    if payload.is_active is not None:
        link.is_active = payload.is_active
    if payload.url is not None:
        link.original_url = payload.url
    db.commit()
    db.refresh(link)
    counts = _click_counts(db, [link.id])
    return _to_out(request, link, counts.get(link.id, 0))


@router.delete("/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(
    link_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    link = _get_owned_link(db, link_id, current_user)
    db.delete(link)  # cliques vão junto (cascade)
    db.commit()


@router.get("/{link_id}/stats", response_model=LinkStats)
def link_stats(
    link_id: int,
    days: int = Query(default=7),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LinkStats:
    if days not in (7, 30):
        raise HTTPException(
            status_code=422,
            detail="O parâmetro days deve ser 7 ou 30.",
        )
    link = _get_owned_link(db, link_id, current_user)

    total = db.scalar(
        select(func.count(Click.id)).where(Click.link_id == link.id)
    ) or 0
    last_click_at = db.scalar(
        select(func.max(Click.clicked_at)).where(Click.link_id == link.id)
    )

    today = utcnow().date()
    first_day = today - timedelta(days=days - 1)
    since = datetime.combine(first_day, time.min)
    rows = db.execute(
        select(func.date(Click.clicked_at), func.count(Click.id))
        .where(Click.link_id == link.id, Click.clicked_at >= since)
        .group_by(func.date(Click.clicked_at))
    ).all()
    # func.date devolve date no Postgres e string no SQLite: normaliza.
    per_day = {str(day): count for day, count in rows}

    daily = [
        DailyClicks(
            date=(first_day + timedelta(days=offset)).isoformat(),
            clicks=per_day.get(
                (first_day + timedelta(days=offset)).isoformat(), 0
            ),
        )
        for offset in range(days)
    ]
    return LinkStats(
        link_id=link.id,
        code=link.code,
        total_clicks=total,
        clicks_today=per_day.get(today.isoformat(), 0),
        last_click_at=last_click_at,
        daily=daily,
    )


def redirect_to_original(
    code: str, request: Request, db: Session = Depends(get_db)
) -> RedirectResponse:
    """Redirect público GET /{code} (registrado por último no main).

    302 (temporário) de propósito: o navegador não guarda o destino em
    cache permanente, então desativar/expirar/trocar o destino do link
    tem efeito imediato — e cada acesso conta como clique.
    """
    link = db.scalar(select(Link).where(Link.code == code))
    if link is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link não encontrado.",
        )
    if not link.is_active or link.is_expired:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Este link foi desativado ou expirou.",
        )

    db.add(
        Click(
            link_id=link.id,
            user_agent=(request.headers.get("user-agent") or "")[:255] or None,
            referrer=(request.headers.get("referer") or "")[:500] or None,
        )
    )
    db.commit()
    return RedirectResponse(url=link.original_url, status_code=302)
