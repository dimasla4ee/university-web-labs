from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.exceptions import ForbiddenError, UnauthorizedError
from app.security import decode_token

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Требуется авторизация: токен отсутствует")

    return decode_token(credentials.credentials, "access")


def require_roles(*allowed: str):
    async def dependency(user: dict = Depends(get_current_user)) -> dict:
        if user.get("role") not in allowed:
            raise ForbiddenError(
                f"Недостаточно прав: требуется роль {', '.join(allowed)}"
            )
        return user

    return dependency
