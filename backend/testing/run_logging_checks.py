import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from httpx import ASGITransport, AsyncClient

from app.database import DB_CONFIG, db
from app import crud
from app.main import app
from app.logging_config import LOG_FILE
from app.config import API_PREFIX

PASSED = 0
FAILED = 0


def check(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
        print(f"  ✅ {name}")
    else:
        FAILED += 1
        print(f"  ❌ {name} {detail}")


async def main():
    log_path = Path(LOG_FILE)
    if log_path.exists():
        with open(log_path, "w", encoding="utf-8"):
            pass

    await db.connect()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as c:
            print("\n💰 Успешная транзакция → INFO")
            r = await c.post(f"{API_PREFIX}/orders", json={
                "customer_name": "Logger Test",
                "customer_email": "logger@example.com",
                "items": [{"product_id": 1, "quantity": 1}],
            })
            check(f"POST {API_PREFIX}/orders → 201", r.status_code == 201, f"({r.status_code})")

            print("\n💥 Искусственный сбой → 500 → ERROR")
            original = crud.get_categories

            async def broken():
                raise RuntimeError("simulated failure for logging test")

            crud.get_categories = broken
            try:
                r = await c.get(f"{API_PREFIX}/categories")
            finally:
                crud.get_categories = original
            check(f"GET {API_PREFIX}/categories → 500", r.status_code == 500, f"({r.status_code})")

            print("\n🔥 Сбой БД → CRITICAL")
            await db.disconnect()
            saved_pw = DB_CONFIG["password"]
            DB_CONFIG["password"] = "definitely-wrong-password"
            try:
                await db.connect()
                check("db.connect() с неверным паролем падает", False)
            except Exception:
                check("db.connect() с неверным паролем упал", True)
            finally:
                DB_CONFIG["password"] = saved_pw
            await db.connect()
    finally:
        await db.disconnect()

    print("\n📄 Проверка файла лога")
    check("файл лога существует", log_path.exists(), f"({log_path})")

    content = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
    lines = [ln for ln in content.splitlines() if ln.strip()]

    ts_re = r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \| "
    level_lines = [
        ln for ln in lines
        if any(lvl in ln for lvl in (" | INFO ", " | WARNING ", " | ERROR ", " | CRITICAL "))
    ]
    check("все записи лога с timestamp",
        len(level_lines) > 0 and all(re.match(ts_re, ln) for ln in level_lines),
        f"({len(level_lines)} записей, {len(lines)} строк всего)")

    check("есть INFO (успешный заказ)",
          any(" | INFO " in ln and "Order created" in ln for ln in lines))
    check("есть ERROR (500)",
          any(" | ERROR " in ln and "Unhandled exception" in ln for ln in lines))
    check("есть CRITICAL (сбой БД)",
          any(" | CRITICAL " in ln and "Failed to create" in ln for ln in lines))

    print(f"\n{'=' * 80}\n📄 {log_path} — последние 12 строк:\n{'=' * 80}")
    for ln in lines[-12:]:
        print(ln)
    print("=" * 80)

    print(f"\n✅ {PASSED}  ❌ {FAILED}")
    sys.exit(0 if FAILED == 0 else 1)


if __name__ == "__main__":
    asyncio.run(main())