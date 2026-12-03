import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from httpx import ASGITransport, AsyncClient

from app.config import API_PREFIX
from app.database import db
from app.main import app

PASSED = 0
FAILED = 0

CREDENTIALS = {
    "admin": ("admin", "Admin#2026"),
    "manager": ("anna.smirnova", "Manager#2026"),
    "user": ("guest", "Guest#2026"),
}


def check(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
        print(f"  ✅ {name}")
    else:
        FAILED += 1
        print(f"  ❌ {name} {detail}")


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def login(client: AsyncClient, role: str) -> dict:
    username, password = CREDENTIALS[role]
    response = await client.post(
        f"{API_PREFIX}/auth/login",
        json={"username": username, "password": password},
    )
    return response.json() if response.status_code == 200 else {}


async def main():
    await db.connect()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client:
            print("\n🔓 Публичный доступ")
            r = await client.get(f"{API_PREFIX}/products")
            check("GET /products без токена — 200", r.status_code == 200, f"({r.status_code})")

            print("\n🔑 Логин")
            tokens = {}
            for role in CREDENTIALS:
                data = await login(client, role)
                tokens[role] = data.get("access_token", "")
                check(f"login {role} — пара токенов",
                      bool(data.get("access_token")) and bool(data.get("refresh_token")))

            refresh_token = (await login(client, "admin")).get("refresh_token", "")

            r = await client.post(
                f"{API_PREFIX}/auth/login",
                json={"username": "admin", "password": "Wrong#2026"},
            )
            check("неверный пароль — 401", r.status_code == 401, f"({r.status_code})")

            print("\n🚫 Анонимные записи")
            r = await client.post(f"{API_PREFIX}/products", json={
                "category_id": 1, "title": "Аноним", "price": 10,
            })
            check("POST /products без токена — 401", r.status_code == 401, f"({r.status_code})")

            print("\n✍️ Матрица прав")
            r = await client.post(
                f"{API_PREFIX}/products",
                json={
                    "category_id": 1,
                    "title": "RBAC Test",
                    "price": 100.0,
                    "description": "rbac",
                    "stock_count": 3,
                },
                headers=auth(tokens["manager"]),
            )
            check("manager POST /products — 201", r.status_code == 201, f"({r.status_code}, {r.text})")
            product_id = r.json().get("product_id")

            r = await client.put(
                f"{API_PREFIX}/products/{product_id}",
                json={
                    "category_id": 1,
                    "title": "RBAC Updated",
                    "price": 150.0,
                    "description": "rbac",
                    "stock_count": 2,
                },
                headers=auth(tokens["manager"]),
            )
            check("manager PUT /products — 200", r.status_code == 200, f"({r.status_code})")

            r = await client.delete(
                f"{API_PREFIX}/products/{product_id}",
                headers=auth(tokens["manager"]),
            )
            check("manager DELETE /products — 403", r.status_code == 403, f"({r.status_code})")
            check("текст отказа про роль", "admin" in r.json().get("detail", ""))

            r = await client.delete(
                f"{API_PREFIX}/products/{product_id}",
                headers=auth(tokens["user"]),
            )
            check("user DELETE /products — 403", r.status_code == 403, f"({r.status_code})")

            r = await client.delete(
                f"{API_PREFIX}/products/{product_id}",
                headers=auth(tokens["admin"]),
            )
            check("admin DELETE /products — 200", r.status_code == 200, f"({r.status_code})")

            print("\n👥 Управление пользователями")
            r = await client.get(f"{API_PREFIX}/users", headers=auth(tokens["manager"]))
            check("manager GET /users — 403", r.status_code == 403, f"({r.status_code})")

            r = await client.get(f"{API_PREFIX}/users", headers=auth(tokens["admin"]))
            check("admin GET /users — 200", r.status_code == 200, f"({r.status_code})")
            users = r.json().get("results", [])
            check("в списке ≥3 пользователей", len(users) >= 3, f"({len(users)})")

            me = next((u for u in users if u["username"] == "admin"), None)
            if me:
                r = await client.patch(
                    f"{API_PREFIX}/users/{me['id']}/role",
                    json={"role": "user"},
                    headers=auth(tokens["admin"]),
                )
                check("смена собственной роли — 403", r.status_code == 403, f"({r.status_code})")

            print("\n🔁 Токены")
            r = await client.get(f"{API_PREFIX}/auth/me", headers=auth(tokens["manager"]))
            check("GET /auth/me — 200", r.status_code == 200, f"({r.status_code})")
            check("роль из БД", r.json().get("role") == "manager", f"({r.json().get('role')})")

            r = await client.post(
                f"{API_PREFIX}/auth/refresh",
                json={"refresh_token": tokens["manager"]},
            )
            check("access вместо refresh — 401", r.status_code == 401, f"({r.status_code})")

            r = await client.post(
                f"{API_PREFIX}/auth/refresh",
                json={"refresh_token": refresh_token},
            )
            check("refresh — 200 и новая пара", r.status_code == 200 and "access_token" in r.json(),
                  f"({r.status_code})")

            print("\n🧂 Пароли")
            r = await client.post(f"{API_PREFIX}/auth/register", json={
                "username": "weak.user",
                "email": "weak@kino.example.ru",
                "password": "12345678",
            })
            check("слабый пароль — 422", r.status_code == 422, f"({r.status_code})")

            r = await client.post(f"{API_PREFIX}/auth/register", json={
                "username": "strong.user",
                "email": "strong@kino.example.ru",
                "password": "Strong#2026",
            })
            check("сильный пароль — 201", r.status_code == 201, f"({r.status_code}, {r.text})")
            check("новая учётная запись получает роль user",
                  r.json().get("role") == "user", f"({r.json().get('role')})")

            async with db.pool.acquire() as conn:
                await conn.execute("DELETE FROM users WHERE username IN ('weak.user', 'strong.user')")
    finally:
        await db.disconnect()

    print(f"\n{'=' * 40}\n✅ {PASSED}  ❌ {FAILED}\n{'=' * 40}")
    sys.exit(0 if FAILED == 0 else 1)


if __name__ == "__main__":
    asyncio.run(main())
