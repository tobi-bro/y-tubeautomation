"""Security utility unit tests."""

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    decrypt_token,
    encrypt_token,
    hash_password,
    is_revoked,
    revoke_token,
    verify_password,
)


def test_password_hashing():
    pwd = "mySuperSecretPassword123!"
    hashed = hash_password(pwd)
    assert hashed != pwd
    assert verify_password(pwd, hashed) is True
    assert verify_password("wrongPassword", hashed) is False


def test_token_encryption():
    raw_token = "ya29.a0ARrdaM-SAMPLE-GOOGLE-OAUTH-REFRESH-TOKEN-xyz123"
    enc = encrypt_token(raw_token)
    assert enc != raw_token
    assert decrypt_token(enc) == raw_token


def test_access_token_lifecycle():
    token = create_access_token("42")
    payload = decode_token(token)
    assert payload is not None
    assert payload["sub"] == "42"
    assert payload["type"] == "access"


def test_refresh_token_type():
    token = create_refresh_token("7")
    payload = decode_token(token)
    assert payload is not None
    assert payload["sub"] == "7"
    assert payload["type"] == "refresh"


def test_token_revocation():
    token = create_access_token("99")
    assert is_revoked(token) is False
    revoke_token(token)
    assert is_revoked(token) is True

    # Invalid token is treated as revoked
    assert is_revoked("garbage") is True


def test_decode_invalid_token():
    assert decode_token("not.a.token") is None
