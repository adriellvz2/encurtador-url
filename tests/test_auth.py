"""Testes de autenticação, health e página inicial."""


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_index_and_static(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Encurtador de URL" in response.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200


def test_register_login_and_me(client):
    created = client.post(
        "/auth/register",
        json={
            "name": "Adriel",
            "email": "adriel@example.com",
            "password": "senha-segura-123",
        },
    )
    assert created.status_code == 201

    duplicate = client.post(
        "/auth/register",
        json={
            "name": "Adriel",
            "email": "adriel@example.com",
            "password": "senha-segura-123",
        },
    )
    assert duplicate.status_code == 409

    wrong = client.post(
        "/auth/login",
        json={"email": "adriel@example.com", "password": "errada-123"},
    )
    assert wrong.status_code == 401

    login = client.post(
        "/auth/login",
        json={"email": "adriel@example.com", "password": "senha-segura-123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "adriel@example.com"

    assert client.get("/me").status_code == 401
    assert client.get("/links").status_code == 401
