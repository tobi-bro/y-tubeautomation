"""Unit tests for token encryption and OAuth state signing."""

import pytest
from app.core.security import (
    encrypt_token,
    decrypt_token,
    create_oauth_state,
    decode_oauth_state,
    create_access_token,
    decode_access_token,
    hash_password,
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
    dec = decrypt_token(enc)
    assert dec == raw_token


def test_oauth_state():
    user_id = 42
    state = create_oauth_state(user_id)
    assert isinstance(state, str)
    decoded_user_id = decode_oauth_state(state)
    assert decoded_user_id == user_id


def test_invalid_oauth_state():
    assert decode_oauth_state("invalid.state.token") is None
    assert decode_oauth_state("") is None
