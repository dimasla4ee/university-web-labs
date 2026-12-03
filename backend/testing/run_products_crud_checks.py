import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from httpx import ASGITransport, AsyncClient
from app.database import db
from app.main import app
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
    await db.connect()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as c:
            login = await c.post(
                f"{API_PREFIX}/auth/login",
                json={"username": "admin", "password": "Admin#2026"},
            )
            token = login.json().get("access_token", "")
            check("логин администратора для CRUD-проверок", bool(token), f"({login.status_code})")
            c.headers["Authorization"] = f"Bearer {token}"

            print("\n📋 GET /api/v1/products (200)")
            r = await c.get(f"{API_PREFIX}/products")
            check("200", r.status_code == 200, f"({r.status_code})")
            data = r.json()
            check("≥6 товаров", len(data["results"]) >= 6,
                  f"({len(data['results'])})")
            check("total ≥6", data["total"] >= 6, f"({data['total']})")
            check("limit=20 по умолчанию", data["limit"] == 20,
                  f"({data['limit']})")
            check("offset=0 по умолчанию", data["offset"] == 0,
                  f"({data['offset']})")
            check("структура: total/limit/offset/results",
                  set(data.keys()) == {"total", "limit", "offset", "results"},
                  f"(keys={set(data.keys())})")

            print("\n📋 GET /api/v1/products?category_id=2&limit=5&offset=0")
            r = await c.get(f"{API_PREFIX}/products",
                            params={"category_id": 2, "limit": 5, "offset": 0})
            data = r.json()
            check("200", r.status_code == 200)
            check("только category_id=2",
                  all(p["category_id"] == 2 for p in data["results"]))
            check("limit=5", data["limit"] == 5, f"({data['limit']})")
            check("offset=0", data["offset"] == 0, f"({data['offset']})")
            check("total ≥ results", data["total"] >= len(data["results"]))

            print("\n📊 Пагинация: total не зависит от limit/offset")
            r = await c.get(f"{API_PREFIX}/products",
                            params={"limit": 2, "offset": 0})
            page1 = r.json()
            r = await c.get(f"{API_PREFIX}/products",
                            params={"limit": 2, "offset": 2})
            page2 = r.json()

            check("page1: 2 результата", len(page1["results"]) == 2,
                  f"({len(page1['results'])})")
            check("page2: 2 результата", len(page2["results"]) == 2,
                  f"({len(page2['results'])})")
            check("total одинаковый на обеих страницах",
                  page1["total"] == page2["total"],
                  f"({page1['total']} vs {page2['total']})")
            check("offset работает: разные id",
                  page1["results"][0]["id"] != page2["results"][0]["id"],
                  f"({page1['results'][0]['id']} vs {page2['results'][0]['id']})")
            check("page1 offset=0", page1["offset"] == 0)
            check("page2 offset=2", page2["offset"] == 2)

            print("\n📊 Пагинация: offset ≥ total → пустой results")
            r = await c.get(f"{API_PREFIX}/products",
                            params={"offset": 10000})
            data = r.json()
            check("200", r.status_code == 200)
            check("results = []", data["results"] == [],
                  f"({data['results']})")
            check("total всё равно известен", data["total"] >= 6,
                  f"({data['total']})")
            check("limit сохранён", data["limit"] == 20, f"({data['limit']})")

            print("\n📊 Пагинация: total с фильтром")
            r = await c.get(f"{API_PREFIX}/products",
                            params={"category_id": 2, "limit": 1})
            data = r.json()
            check("limit=1 → 1 результат", len(data["results"]) == 1,
                  f"({len(data['results'])})")
            check("total=2 (два фильма в категории «Драма»)",
                  data["total"] == 2, f"({data['total']})")

            print("\n🔎 GET /api/v1/products/3 (200)")
            r = await c.get(f"{API_PREFIX}/products/3")
            check("200", r.status_code == 200)
            check("title=Праймтайм", r.json()["title"] == "Праймтайм")

            print("\n🔎 GET /api/v1/products/99999 (404)")
            r = await c.get(f"{API_PREFIX}/products/99999")
            check("404", r.status_code == 404, f"({r.status_code})")

            print("\n➕ POST /api/v1/products (201)")
            r = await c.post(f"{API_PREFIX}/products", json={
                "category_id": 1,
                "title": "Lab4 Test Product",
                "price": 100.0,
                "description": "for testing",
                "stock_count": 5,
            })
            check("201", r.status_code == 201, f"({r.status_code}, {r.text})")
            new_id = r.json()["product_id"]

            print("\n➕ POST /api/v1/products price=-1 (422)")
            r = await c.post(f"{API_PREFIX}/products", json={
                "category_id": 1, "title": "Bad", "price": -1,
            })
            check("422", r.status_code == 422)

            print("\n✏️  PUT /api/v1/products/{id} (200)")
            r = await c.put(f"{API_PREFIX}/products/{new_id}", json={
                "category_id": 2,
                "title": "Lab4 Updated",
                "price": 200.0,
                "description": "updated",
                "stock_count": 10,
            })
            check("200", r.status_code == 200, f"({r.status_code}, {r.text})")
            body = r.json()
            check("title обновлён", body["title"] == "Lab4 Updated")
            check("category_id обновлён", body["category_id"] == 2)
            check("price обновлён", float(body["price"]) == 200.0)
            check("stock_count обновлён", body["stock_count"] == 10)

            print("\n✏️  PUT /api/v1/products/99999 (404)")
            r = await c.put(f"{API_PREFIX}/products/99999", json={
                "category_id": 1, "title": "X", "price": 1.0,
            })
            check("404", r.status_code == 404, f"({r.status_code})")

            print("\n✏️  PUT /api/v1/products/{id} category_id=99999 (400)")
            r = await c.put(f"{API_PREFIX}/products/{new_id}", json={
                "category_id": 99999, "title": "X", "price": 1.0,
            })
            check("400", r.status_code == 400, f"({r.status_code}, {r.text})")

            print("\n🗑️  DELETE /api/v1/products/{id} (200)")
            r = await c.delete(f"{API_PREFIX}/products/{new_id}")
            check("200", r.status_code == 200, f"({r.status_code})")
            check("deleted=True", r.json().get("deleted") is True)
            check("id в ответе", r.json().get("id") == new_id)

            print("\n🗑️  DELETE повторно (404)")
            r = await c.delete(f"{API_PREFIX}/products/{new_id}")
            check("404", r.status_code == 404, f"({r.status_code})")

            print("\n🗑️  DELETE товара из заказа (400)")
            async with db.pool.acquire() as conn:
                used_pid = await conn.fetchval(
                    "SELECT product_id FROM order_items LIMIT 1"
                )
            if used_pid:
                r = await c.delete(f"{API_PREFIX}/products/{used_pid}")
                check("400", r.status_code == 400, f"({r.status_code}, {r.text})")
                r = await c.get(f"{API_PREFIX}/products/{used_pid}")
                check("товар не удалён", r.status_code == 200)
            else:
                print("  ⚠️  пропущено: нет товаров в order_items")
    finally:
        await db.disconnect()

    print(f"\n{'=' * 40}\n✅ {PASSED}  ❌ {FAILED}\n{'=' * 40}")
    sys.exit(0 if FAILED == 0 else 1)


if __name__ == "__main__":
    asyncio.run(main())