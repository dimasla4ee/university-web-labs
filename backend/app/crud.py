from __future__ import annotations
import json
import asyncpg
from app.database import db
import logging
from app.exceptions import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    UnprocessableError,
)

logger = logging.getLogger(__name__)


async def get_categories() -> list[dict]:
    query = """
        SELECT c.id, c.name, c.slug, COUNT(p.id) AS product_count
        FROM categories c
        LEFT JOIN products p ON p.category_id = c.id
        GROUP BY c.id, c.name, c.slug
        ORDER BY c.id
    """
    async with db.pool.acquire() as conn:
        rows = await conn.fetch(query)
    return [dict(r) for r in rows]


async def get_products(
    category_id: int | None = None,
    tag_id: int | None = None,
    search: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    limit = max(1, min(limit, 100))
    offset = max(0, offset)

    conditions: list[str] = []
    params: list = []

    if category_id is not None:
        params.append(category_id)
        conditions.append(f"p.category_id = ${len(params)}")

    if min_price is not None:
        params.append(min_price)
        conditions.append(f"p.price >= ${len(params)}")

    if max_price is not None:
        params.append(max_price)
        conditions.append(f"p.price <= ${len(params)}")

    if search:
        params.append(f"%{search}%")
        conditions.append(
            f"(p.title ILIKE ${len(params)} OR p.description ILIKE ${len(params)})"
        )

    join_tags = ""
    if tag_id is not None:
        join_tags = "JOIN product_tags pt ON pt.product_id = p.id"
        params.append(tag_id)
        conditions.append(f"pt.tag_id = ${len(params)}")

    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    count_query = f"""
        SELECT COUNT(DISTINCT p.id) AS total
        FROM products p
        {join_tags}
        {where_clause}
    """

    limit_param = len(params) + 1
    offset_param = len(params) + 2
    main_params = params + [limit, offset]

    main_query = f"""
        SELECT
            p.id, p.category_id, p.title, p.price,
            p.description, p.stock_count,
            c.name AS category_name
        FROM products p
        JOIN categories c ON c.id = p.category_id
        {join_tags}
        {where_clause}
        ORDER BY p.id
        LIMIT ${limit_param} OFFSET ${offset_param}
    """

    async with db.pool.acquire() as conn:
        total = await conn.fetchval(count_query, *params)
        rows = await conn.fetch(main_query, *main_params)

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "results": [dict(r) for r in rows],
    }


async def get_product_by_id(product_id: int) -> dict | None:
    query = """
        SELECT
            p.id, p.category_id, p.title, p.price,
            p.description, p.stock_count,
            c.name AS category_name,
            COALESCE(
                (
                    SELECT json_agg(json_build_object('id', t.id, 'name', t.name)
                                    ORDER BY t.id)
                    FROM product_tags pt
                    JOIN tags t ON t.id = pt.tag_id
                    WHERE pt.product_id = p.id
                ),
                '[]'::json
            ) AS tags
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE p.id = $1
    """
    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(query, product_id)

    if row is None:
        return None

    result = dict(row)
    if isinstance(result["tags"], str):
        result["tags"] = json.loads(result["tags"])
    return result


async def create_order(
    customer_name: str,
    customer_email: str | None,
    items: list[dict],
) -> int:
    if not items:
        raise UnprocessableError("Заказ должен содержать хотя бы один товар")

    merged: dict[int, int] = {}
    for item in items:
        pid = item["product_id"]
        qty = item["quantity"]
        if qty <= 0:
            raise UnprocessableError(f"Количество товара {pid} должно быть положительным")
        merged[pid] = merged.get(pid, 0) + qty

    async with db.pool.acquire() as conn:
        async with conn.transaction():
            product_ids = sorted(merged.keys())

            total_price = 0.0
            line_items: list[tuple[int, int, float]] = []

            for pid in product_ids:
                row = await conn.fetchrow(
                    "SELECT id, price, stock_count FROM products WHERE id = $1 FOR UPDATE",
                    pid,
                )

                if row is None:
                    logger.warning("Product not found: product_id=%d", pid)
                    raise NotFoundError(f"Товар с id={pid} не найден")
                
                qty = merged[pid]
                if row["stock_count"] < qty:
                    logger.warning(
                        "Insufficient stock: product_id=%d requested=%d available=%d",
                        pid, qty, row["stock_count"],
                    )
                    raise BadRequestError(
                        f"Недостаточно товара id={pid} на складе: "
                        f"запрошено {qty}, доступно {row['stock_count']}"
                    )
                price = float(row["price"])
                total_price += price * qty
                line_items.append((pid, qty, price))

            for pid, qty, _ in line_items:
                await conn.execute(
                    "UPDATE products SET stock_count = stock_count - $1 WHERE id = $2",
                    qty, pid,
                )

            order_id = await conn.fetchval(
                "INSERT INTO orders (customer_name, customer_email, total_price) "
                "VALUES ($1, $2, $3) RETURNING id",
                customer_name, customer_email, total_price,
            )

            for pid, qty, price in line_items:
                await conn.execute(
                    "INSERT INTO order_items "
                    "(order_id, product_id, quantity, price_at_purchase) "
                    "VALUES ($1, $2, $3, $4)",
                    order_id, pid, qty, price,
                )

            logger.info(
                "Order created: order_id=%s customer=%s items=%d total=%.2f",
                order_id, customer_name, len(line_items), total_price,
            )
            return order_id


async def create_product(
    category_id: int,
    title: str,
    price: float,
    description: str | None,
    stock_count: int,
) -> int:
    async with db.pool.acquire() as conn:
        exists = await conn.fetchval(
            "SELECT 1 FROM categories WHERE id = $1", category_id
        )
        if not exists:
            raise NotFoundError(f"Категория с id={category_id} не найдена")

        product_id = await conn.fetchval(
            """
            INSERT INTO products (category_id, title, price, description, stock_count)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING id
            """,
            category_id, title, price, description, stock_count,
        )
        return product_id


async def update_product(
    product_id: int,
    category_id: int,
    title: str,
    price: float,
    description: str | None,
    stock_count: int,
) -> dict:
    async with db.pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                """
                UPDATE products
                SET category_id = $1, title = $2, price = $3,
                    description = $4, stock_count = $5
                WHERE id = $6
                RETURNING id, category_id, title, price, description, stock_count
                """,
                category_id, title, price, description, stock_count, product_id,
            )
        except asyncpg.ForeignKeyViolationError:
            raise BadRequestError(f"Категория с id={category_id} не существует")
        if row is None:
            raise NotFoundError(f"Товар с id={product_id} не найден")
        return dict(row)


async def delete_product(product_id: int) -> None:
    async with db.pool.acquire() as conn:
        try:
            result = await conn.execute(
                "DELETE FROM products WHERE id = $1", product_id
            )
        except asyncpg.ForeignKeyViolationError:
            raise BadRequestError(
                f"Товар с id={product_id} используется в заказах и не может быть удалён"
            )
        if result == "DELETE 0":
            raise NotFoundError(f"Товар с id={product_id} не найден")

async def create_user(
    username: str,
    email: str,
    password_hash: str,
    role: str = "user",
) -> dict:
    async with db.pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                """
                INSERT INTO users (username, email, password_hash, role)
                VALUES ($1, $2, $3, $4)
                RETURNING id, username, email, role, created_at
                """,
                username, email, password_hash, role,
            )
        except asyncpg.UniqueViolationError:
            raise ConflictError(
                f"Пользователь «{username}» или email {email} уже существует"
            )
        return dict(row)


async def get_user_by_username(username: str) -> dict | None:
    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, username, email, password_hash, role, created_at
            FROM users
            WHERE username = $1
            """,
            username,
        )
    return dict(row) if row else None


async def get_user_by_id(user_id: int) -> dict | None:
    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, username, email, role, created_at
            FROM users
            WHERE id = $1
            """,
            user_id,
        )
    return dict(row) if row else None


async def list_users() -> list[dict]:
    async with db.pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, username, email, role, created_at
            FROM users
            ORDER BY id
            """
        )
    return [dict(row) for row in rows]


async def update_user_role(user_id: int, role: str) -> dict:
    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE users SET role = $1
            WHERE id = $2
            RETURNING id, username, email, role, created_at
            """,
            role, user_id,
        )
    if row is None:
        raise NotFoundError(f"Пользователь с id={user_id} не найден")
    return dict(row)
