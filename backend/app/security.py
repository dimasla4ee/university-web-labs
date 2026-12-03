import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    BCRYPT_ROUNDS,
    JWT_ALGORITHM,
    JWT_SECRET_KEY,
    LOGIN_LOCK_MINUTES,
    LOGIN_MAX_ATTEMPTS,
    REFRESH_TOKEN_EXPIRE_DAYS,
)
from app.exceptions import UnauthorizedError

_failed_attempts: dict[str, list[float]] = defaultdict(list)


def _secret() -> str:
    if not JWT_SECRET_KEY:
        raise RuntimeError(
            "JWT_SECRET_KEY не задан: добавьте его в .env (см. .env.example)"
        )
    return JWT_SECRET_KEY


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _create_token(user: dict, token_type: str, lifetime: timedelta) -> str:
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user["id"]),
        "username": user["username"],
        "role": user["role"],
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
    }

    return jwt.encode(payload, _secret(), algorithm=JWT_ALGORITHM)


def create_access_token(user: dict) -> str:
    return _create_token(user, "access", timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))


def create_refresh_token(user: dict) -> str:
    return _create_token(user, "refresh", timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS))


def decode_token(token: str, expected_type: str = "access") -> dict:
    try:
        payload = jwt.decode(token, _secret(), algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise UnauthorizedError("Токен просрочен")
    except jwt.InvalidTokenError:
        raise UnauthorizedError("Токен отсутствует, недействителен или просрочен")

    if payload.get("type") != expected_type:
        raise UnauthorizedError("Неверный тип токена")

    return payload


def _recent_failures(username: str) -> list[float]:
    threshold = time.time() - LOGIN_LOCK_MINUTES * 60
    attempts = [moment for moment in _failed_attempts[username] if moment > threshold]
    _failed_attempts[username] = attempts
    return attempts


def is_locked(username: str) -> bool:
    return len(_recent_failures(username)) >= LOGIN_MAX_ATTEMPTS


def register_failure(username: str) -> None:
    _recent_failures(username)
    _failed_attempts[username].append(time.time())


def reset_failures(username: str) -> None:
    _failed_attempts.pop(username, None)
