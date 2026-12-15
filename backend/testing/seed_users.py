import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from asyncpg.exceptions import UndefinedTableError

from app.database import db
from app.security import hash_password

USERS = [
    ("admin", "admin@kino.example.ru", "Admin#2026", "admin"),
    ("anna.smirnova", "anna@kino.example.ru", "Manager#2026", "manager"),
    ("guest", "guest@kino.example.ru", "Guest#2026", "user"),
]


async def main():
    await db.connect()
    try:
        async with db.pool.acquire() as conn:
            for username, email, password, role in USERS:
                await conn.execute(
                    """
                    INSERT INTO users (username, email, password_hash, role)
                    VALUES ($1, $2, $3, $4)
                    ON CONFLICT (username) DO UPDATE
                    SET email = EXCLUDED.email,
                        password_hash = EXCLUDED.password_hash,
                        role = EXCLUDED.role
                    """,
                    username, email, hash_password(password), role,
                )
                print(f"{role:8} {username:15} {password}")
    except UndefinedTableError:
        print(
            "Таблица users отсутствует: база создана до появления миграции.\n"
            "Примените миграцию и повторите запуск:\n"
            "  docker compose -p cinema exec -T db psql -U cinema_app -d cinema_db "
            "< db/migrations/001_users.sql",
            file=sys.stderr,
        )
        sys.exit(1)
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
