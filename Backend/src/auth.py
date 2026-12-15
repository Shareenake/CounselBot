import hashlib
import hmac
import json
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import jwt

from configs.configurations import ROLE_COLLECTIONS

PASSWORD_ITERATIONS = 600_000
PASSWORD_HASH_PATTERN = re.compile(
    r"^pbkdf2_sha256\$(\d+)\$([0-9a-f]{32})\$([0-9a-f]{64})$"
)


@dataclass(frozen=True)
class UserAccount:
    username: str
    password_hash: str
    role: str
    matters: tuple[str, ...]


@dataclass(frozen=True)
class Principal:
    username: str
    role: str
    matters: tuple[str, ...]


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS,
    )
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def _valid_password_hash(encoded: str) -> bool:
    match = PASSWORD_HASH_PATTERN.fullmatch(encoded)
    if match is None:
        return False
    iterations = int(match.group(1))
    return 100_000 <= iterations <= 2_000_000


def verify_password(password: str, encoded: str) -> bool:
    match = PASSWORD_HASH_PATTERN.fullmatch(encoded)
    if match is None:
        return False
    iterations = int(match.group(1))
    if not 100_000 <= iterations <= 2_000_000:
        return False
    salt = bytes.fromhex(match.group(2))
    expected = bytes.fromhex(match.group(3))
    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(actual, expected)


def load_user_accounts(path: Path) -> dict[str, UserAccount]:
    try:
        config: Any = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(
            f"User configuration file not found: {path}. "
            "Create it using the format documented in Backend/README.md."
        ) from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON in user configuration file: {path}") from exc

    if not isinstance(config, dict) or not isinstance(config.get("users"), list):
        raise RuntimeError("User configuration must contain a 'users' array")

    accounts: dict[str, UserAccount] = {}
    for entry in config["users"]:
        if not isinstance(entry, dict):
            raise RuntimeError("Each user entry must be a JSON object")
        username = entry.get("username")
        password_hash = entry.get("password_hash")
        role = entry.get("role")
        matters = entry.get("matters")
        if (
            not isinstance(username, str)
            or not username
            or not isinstance(password_hash, str)
            or not _valid_password_hash(password_hash)
            or not isinstance(role, str)
            or role not in ROLE_COLLECTIONS
            or not isinstance(matters, list)
            or any(not isinstance(matter, str) or not matter for matter in matters)
            or ("*" in matters and len(matters) != 1)
        ):
            raise RuntimeError(f"Invalid account configuration for {username!r}")
        if username in accounts:
            raise RuntimeError(f"Duplicate username in account configuration: {username}")
        accounts[username] = UserAccount(
            username=username,
            password_hash=password_hash,
            role=role,
            matters=tuple(matters),
        )

    if not accounts:
        raise RuntimeError("User configuration must contain at least one account")
    return accounts


def make_session_token(
    principal: Principal,
    secret: str,
    expires_in_seconds: int,
) -> str:
    if expires_in_seconds < 1:
        raise ValueError("Session token lifetime must be positive")
    payload = {
        "sub": principal.username,
        "role": principal.role,
        "matters": list(principal.matters),
        "iat": int(time.time()),
        "exp": int(time.time()) + expires_in_seconds,
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_session_token(token: str, secret: str) -> Principal:
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"require": ["iat", "exp", "sub", "role", "matters"]},
        )
    except jwt.PyJWTError as exc:
        raise ValueError("Invalid or expired session token") from exc

    username = payload.get("sub")
    role = payload.get("role")
    matters = payload.get("matters")
    if (
        not isinstance(username, str)
        or not username
        or not isinstance(role, str)
        or not re.fullmatch(r"[a-z][a-z0-9_]*", role)
        or not isinstance(matters, list)
        or any(not isinstance(matter, str) or not matter for matter in matters)
        or ("*" in matters and len(matters) != 1)
    ):
        raise ValueError("Invalid session token claims")
    return Principal(username=username, role=role, matters=tuple(matters))
