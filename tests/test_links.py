"""Testes de links: criação, alias, validação, redirect e isolamento."""

import re
from datetime import timedelta

from conftest import TestingSessionLocal
from app.models import Link, utcnow


def _create(client, headers, **payload):
    payload.setdefault("url", "https://example.com/pagina-longa")
    return client.post("/links", json=payload, headers=headers)


def test_create_link_generates_base62_code(client, auth_headers):
    response = _create(client, auth_headers)
    assert response.status_code == 201
    data = response.json()
    assert re.fullmatch(r"[A-Za-z0-9]{7}", data["code"])
    assert data["short_url"].endswith("/" + data["code"])
    assert data["is_active"] is True
    assert data["expires_at"] is None
    assert data["total_clicks"] == 0

    listed = client.get("/links", headers=auth_headers)
    assert [link["id"] for link in listed.json()] == [data["id"]]


def test_custom_alias_and_duplicate(client, auth_headers):
    created = _create(client, auth_headers, custom_alias="meu-link_1")
    assert created.status_code == 201
    assert created.json()["code"] == "meu-link_1"

    duplicate = _create(client, auth_headers, custom_alias="meu-link_1")
    assert duplicate.status_code == 409


def test_reserved_and_invalid_alias(client, auth_headers):
    for alias in ("docs", "health", "links", "login"):
        response = _create(client, auth_headers, custom_alias=alias)
        assert response.status_code == 422, alias

    for alias in ("ab", "com espaço", "a/b", "x" * 31):
        response = _create(client, auth_headers, custom_alias=alias)
        assert response.status_code == 422, alias


def test_invalid_destination_url(client, auth_headers):
    for url in (
        "javascript:alert(1)",
        "data:text/html,oi",
        "file:///etc/passwd",
        "example.com/sem-esquema",
        "https://",
        "",
    ):
        response = _create(client, auth_headers, url=url)
        assert response.status_code == 422, url


def test_redirect_registers_click(client, auth_headers):
    created = _create(client, auth_headers, custom_alias="destino").json()

    response = client.get(
        "/destino",
        headers={"User-Agent": "pytest", "Referer": "https://origem.example/"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["location"] == "https://example.com/pagina-longa"

    fetched = client.get(f"/links/{created['id']}", headers=auth_headers)
    assert fetched.json()["total_clicks"] == 1


def test_redirect_unknown_code_404(client):
    assert client.get("/naoexiste", follow_redirects=False).status_code == 404


def test_disabled_and_expired_link_410(client, auth_headers):
    created = _create(client, auth_headers, custom_alias="pausado").json()
    patched = client.patch(
        f"/links/{created['id']}",
        json={"is_active": False},
        headers=auth_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["is_active"] is False
    assert client.get("/pausado", follow_redirects=False).status_code == 410

    # Reativar volta a redirecionar.
    client.patch(
        f"/links/{created['id']}",
        json={"is_active": True},
        headers=auth_headers,
    )
    assert client.get("/pausado", follow_redirects=False).status_code == 302

    # Expiração: cria com prazo e volta o relógio do banco para o passado.
    expiring = _create(
        client, auth_headers, custom_alias="temporario", expires_in_days=7
    ).json()
    assert expiring["expires_at"] is not None
    assert client.get("/temporario", follow_redirects=False).status_code == 302

    db = TestingSessionLocal()
    link = db.get(Link, expiring["id"])
    link.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    db.close()

    assert client.get("/temporario", follow_redirects=False).status_code == 410


def test_update_destination_and_empty_patch(client, auth_headers):
    created = _create(client, auth_headers, custom_alias="movel").json()

    patched = client.patch(
        f"/links/{created['id']}",
        json={"url": "https://example.org/novo-destino"},
        headers=auth_headers,
    )
    assert patched.status_code == 200
    response = client.get("/movel", follow_redirects=False)
    assert response.headers["location"] == "https://example.org/novo-destino"

    empty = client.patch(
        f"/links/{created['id']}", json={}, headers=auth_headers
    )
    assert empty.status_code == 422


def test_isolation_between_users(client, auth_headers, other_auth_headers):
    created = _create(client, auth_headers, custom_alias="privado").json()

    assert client.get("/links", headers=other_auth_headers).json() == []
    for method, path, kwargs in (
        ("GET", f"/links/{created['id']}", {}),
        ("PATCH", f"/links/{created['id']}", {"json": {"is_active": False}}),
        ("DELETE", f"/links/{created['id']}", {}),
        ("GET", f"/links/{created['id']}/stats", {}),
    ):
        response = client.request(
            method, path, headers=other_auth_headers, **kwargs
        )
        assert response.status_code == 404, (method, path)

    # O redirect continua público.
    assert client.get("/privado", follow_redirects=False).status_code == 302


def test_delete_link(client, auth_headers):
    created = _create(client, auth_headers, custom_alias="apagar").json()
    client.get("/apagar", follow_redirects=False)

    deleted = client.delete(f"/links/{created['id']}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.get("/apagar", follow_redirects=False).status_code == 404
    assert client.get("/links", headers=auth_headers).json() == []


def test_rate_limit(client, auth_headers, monkeypatch):
    monkeypatch.setenv("LINK_CREATE_RATE_LIMIT_PER_MINUTE", "3")
    for i in range(3):
        assert _create(client, auth_headers, custom_alias=f"limite-{i}").status_code == 201
    blocked = _create(client, auth_headers, custom_alias="limite-extra")
    assert blocked.status_code == 429
