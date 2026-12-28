"""Password hashing and password rules.

New passwords are hashed with Argon2id. Hashes written by the previous scheme
(SHA-256 with a per-user salt) still verify, and are replaced with Argon2id
the next time that user signs in.
"""
from __future__ import annotations

import hashlib
import hmac
from typing import Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

# Passwords that must never be accepted however long they are padded.
_COMMON = {
    "password123", "password1234", "password12345", "passwordpassword", "123456789012", "1234567890123",
    "qwertyuiopas", "qwertyuiop12", "qwerty123456", "letmeinletmein", "adminadminadmin", "administrator",
    "changemechangeme", "welcomewelcome", "welcome12345", "iloveyou1234", "complyline123", "companycompany",
}

_hasher = PasswordHasher()
# Verified against when the account does not exist, so a missing account takes as long as a wrong password.
_DUMMY_HASH = _hasher.hash("not-a-real-account-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def _legacy_hash(password: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}{password}".encode()).hexdigest()


def verify_password(password: str, stored_hash: Optional[str], legacy_salt: str = "") -> tuple[bool, bool]:
    """Returns (matches, needs_rehash)."""
    if not stored_hash:
        _burn(password)
        return False, False
    if stored_hash.startswith("$argon2"):
        try:
            _hasher.verify(stored_hash, password)
        except (VerificationError, InvalidHashError):
            return False, False
        return True, _hasher.check_needs_rehash(stored_hash)
    matches = hmac.compare_digest(_legacy_hash(password, legacy_salt or ""), stored_hash)
    return matches, matches


def _burn(password: str) -> None:
    try:
        _hasher.verify(_DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        pass


def burn_time(password: str) -> None:
    """Spend the same effort as a real check, for accounts that do not exist."""
    _burn(password)


def password_problem(password: str, email: str = "") -> Optional[str]:
    """Why this password is not acceptable, or None when it is."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Password must be at most {MAX_PASSWORD_LENGTH} characters."
    lowered = password.lower()
    if lowered in _COMMON or len(set(lowered)) < 5:
        return "That password is too easy to guess. Choose a longer, less common one."
    local_part = email.split("@")[0].lower() if email else ""
    if email and (lowered == email.lower() or (len(local_part) >= 4 and lowered.startswith(local_part)
                                               and len(lowered) - len(local_part) < 6)):
        return "Password must not be based on the email address."
    return None
