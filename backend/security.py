"""Password hashing and login tokens, using only Python's standard library."""

import hashlib
import hmac
import secrets

# scrypt is slow on purpose, so guessing passwords from a stolen hash is slow.
SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    """Return a string to store instead of the password."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, salt_hex, digest_hex = stored.split("$")
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **SCRYPT)
    # compare_digest takes the same time however many characters match.
    return hmac.compare_digest(digest.hex(), digest_hex)


def new_token() -> str:
    """A random login token for the browser to send with each request."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """The database keeps only this, so its copy cannot be used to sign in."""
    return hashlib.sha256(token.encode()).hexdigest()
