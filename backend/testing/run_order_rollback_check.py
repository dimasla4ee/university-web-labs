import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import db
from app.crud import create_order, get_product_by_id


async def snapshot():
    """Снимок состояния БД до и после — чтобы сравнивать."""
    async with db.pool.acquire() as conn:
        orders = await conn.fetchval("SELECT COUNT(*) FROM orders")
        items = await conn.fetchval("SELECT COUNT(*) FROM order_items")
        stocks = await conn.fetch(
            "SELECT id, stock_count FROM products ORDER BY id"
        )
        return {
            "orders": orders,
            "items": items,
            "stocks": {r["id"]: r["stock_count"] for r in stocks},
        }


async def main():
    await db.connect()
    try:
        print("📸 Снимок ДО")
        before = await snapshot()
        print(f"  orders={before['orders']} items={before['items']}")

        print("\n🧨 Попытка заказать 1×товар#1 + 999999×товар#5")
        try:
            await create_order(
                customer_name="Test Rollback",
                customer_email=None,
                items=[
                    {"product_id": 1, "quantity": 1},
                    {"product_id": 5, "quantity": 999999},
                ],
            )
            print("  ❌ Ошибка не возникла — плохо")
        except ValueError as e:
            print(f"  ✅ ValueError: {e}")

        print("\n📸 Снимок ПОСЛЕ")
        after = await snapshot()
        print(f"  orders={after['orders']} items={after['items']}")

        print("\n🔎 Сравнение")
        ok = True
        if before["orders"] != after["orders"]:
            print(f"  ❌ orders изменилось: {before['orders']} → {after['orders']}")
            ok = False
        else:
            print(f"  ✅ orders не изменилось: {after['orders']}")

        if before["items"] != after["items"]:
            print(f"  ❌ order_items изменилось: {before['items']} → {after['items']}")
            ok = False
        else:
            print(f"  ✅ order_items не изменилось: {after['items']}")

        for pid, stock_before in before["stocks"].items():
            stock_after = after["stocks"][pid]
            if stock_before != stock_after:
                print(f"  ❌ stock товара#{pid}: {stock_before} → {stock_after}")
                ok = False

        if ok:
            print("  ✅ остатки товаров не изменились")
            print("\n🎉 ТРАНЗАКЦИЯ ОТКАТИЛАСЬ ПОЛНОСТЬЮ")
        else:
            print("\n💥 ЧАСТИЧНЫЕ ИЗМЕНЕНИЯ — транзакция работает неправильно")

        sys.exit(0 if ok else 1)
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())