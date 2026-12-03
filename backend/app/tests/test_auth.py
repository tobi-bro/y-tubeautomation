"""Authentication endpoint tests."""

from __future__ import annotations



def _auth_headers(client, email: str, password: str) -> dict:
    """Register + log in a user and return Bearer auth headers."""
    client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "name": "Tester"},
    )
    res = client.post(
        "/api/auth/login",
        data={"username": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_register_and_login(client):
    res = client.post(
        "/api/auth/register",
        json={"email": "alice@tobi.studio", "password": "secret123", "name": "Alice"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["email"] == "alice@tobi.studio"
    assert data["name"] == "Alice"
    assert data["id"] == 1

    # Duplicate email
    res2 = client.post(
        "/api/auth/register",
        json={"email": "alice@tobi.studio", "password": "secret123", "name": "Alice"},
    )
    assert res2.status_code == 400
    assert res2.json()["error"]["code"] == "email_exists"

    # Login
    login = client.post(
        "/api/auth/login",
        data={"username": "alice@tobi.studio", "password": "secret123"},
    )
    assert login.status_code == 200, login.text
    token_data = login.json()
    assert "access_token" in token_data
    assert "refresh_token" in token_data
    assert token_data["token_type"] == "bearer"

    # Wrong password
    bad = client.post(
        "/api/auth/login",
        data={"username": "alice@tobi.studio", "password": "wrong"},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_credentials"


def test_me_requires_auth(client):
    res = client.get("/api/auth/me")
    assert res.status_code == 401


def test_me(client):
    _auth_headers(client, "bob@tobi.studio", "secret123")
    token = client.post(
        "/api/auth/login",
        data={"username": "bob@tobi.studio", "password": "secret123"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    res = client.get("/api/auth/me", headers=headers)
    assert res.status_code == 200
    assert res.json()["email"] == "bob@tobi.studio"


def test_refresh_rotation(client):
    _auth_headers(client, "carol@tobi.studio", "secret123")
    token = client.post(
        "/api/auth/login",
        data={"username": "carol@tobi.studio", "password": "secret123"},
    ).json()
    refresh = token["refresh_token"]

    # Rotate
    rotated = client.post(
        "/api/auth/refresh",
        json={"refresh_token": refresh},
    )
    assert rotated.status_code == 200, rotated.text
    new_tokens = rotated.json()
    assert new_tokens["access_token"] != token["access_token"]
    assert new_tokens["refresh_token"] != refresh

    # Old refresh token is now revoked
    again = client.post(
        "/api/auth/refresh",
        json={"refresh_token": refresh},
    )
    assert again.status_code == 401
    assert again.json()["error"]["code"] == "invalid_token"

    # New refresh token works
    again2 = client.post(
        "/api/auth/refresh",
        json={"refresh_token": new_tokens["refresh_token"]},
    )
    assert again2.status_code == 200


def test_logout(client):
    _auth_headers(client, "dave@tobi.studio", "secret123")
    token = client.post(
        "/api/auth/login",
        data={"username": "dave@tobi.studio", "password": "secret123"},
    ).json()
    refresh = token["refresh_token"]

    res = client.post(
        "/api/auth/logout",
        json={"refresh_token": refresh},
    )
    assert res.status_code == 200
    assert res.json()["message"] == "Logged out"

    # Refresh token revoked
    res2 = client.post(
        "/api/auth/refresh",
        json={"refresh_token": refresh},
    )
    assert res2.status_code == 401


def test_refresh_invalid_token(client):
    res = client.post(
        "/api/auth/refresh",
        json={"refresh_token": "not.a.valid.token"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "invalid_token"



