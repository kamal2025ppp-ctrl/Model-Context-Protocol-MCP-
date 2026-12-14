"""Password hashing with bounded scrypt parameters."""

import hashlib
import hmac
import secrets

N = 2**15
R = 8
P = 3
MAX_MEMORY = 64 * 1024 * 1024


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=N,
        r=R,
        p=P,
        maxmem=MAX_MEMORY,
        dklen=32,
    )


def validate_password(password: str) -> None:
    if not 12 <= len(password) <= 128 or len(password.encode("utf-8")) > 512:
        raise ValueError("Password must contain 12 to 128 characters")


def hash_password(password: str) -> str:
    validate_password(password)
    salt = secrets.token_bytes(16)
    digest = _derive(password, salt)
    return f"scrypt$v1${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        if len(password) > 128 or len(password.encode("utf-8")) > 512:
            return False
        algorithm, version, salt_hex, digest_hex = encoded.split("$")
        if algorithm != "scrypt" or version != "v1":
            return False
        salt = bytes.fromhex(salt_hex)
        digest = bytes.fromhex(digest_hex)
        if len(salt) != 16 or len(digest) != 32:
            return False
        return hmac.compare_digest(_derive(password, salt), digest)
    except (ValueError, UnicodeError):
        return False
