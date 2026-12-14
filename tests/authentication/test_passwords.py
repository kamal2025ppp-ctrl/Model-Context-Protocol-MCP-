import pytest

from app.authentication.passwords import hash_password, validate_password, verify_password
from app.authentication.tokens import new_token, token_hash


def test_scrypt_salts_and_verification():
    password = "test-only-strong-password"
    first = hash_password(password)
    second = hash_password(password)
    assert first != second
    assert password not in first
    assert verify_password(password, first)
    assert not verify_password("incorrect-password", first)
    assert not verify_password(password, "invalid")
    assert not verify_password(password, "scrypt$v1$00$00")


@pytest.mark.parametrize("value", ["", "short", "x" * 129])
def test_password_length(value):
    with pytest.raises(ValueError):
        validate_password(value)


def test_opaque_tokens():
    first, second = new_token(), new_token()
    assert len(first) == 43
    assert first != second
    assert len(token_hash(first)) == 64
    assert token_hash(first) != first
    assert token_hash("invalid") is None
    assert token_hash(None) is None
