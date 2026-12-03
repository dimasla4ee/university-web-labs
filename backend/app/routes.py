import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, field_validator

from app import crud
from app.config import API_PREFIX, ACCESS_TOKEN_EXPIRE_MINUTES
from app.dependencies import get_current_user, require_roles
from app.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    is_locked,
    register_failure,
    reset_failures,
    verify_password,
)

router = APIRouter(prefix=API_PREFIX, tags=["cinema"])

PASSWORD_PATTERN = re.compile(
    r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^\w\s]).{8,72}$"
)


class OrderItemIn(BaseModel):
    product_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0)


class OrderCreateIn(BaseModel):
    customer_name: str = Field(..., min_length=1, max_length=150)
    customer_email: EmailStr | None = None
    items: list[OrderItemIn] = Field(..., min_length=1)


class ProductCreateIn(BaseModel):
    category_id: int = Field(..., gt=0)
    title: str = Field(..., min_length=1, max_length=200)
    price: float = Field(..., ge=0)
    description: str | None = Field(None, max_length=5000)
    stock_count: int = Field(0, ge=0)


class ProductOut(BaseModel):
    id: int
    category_id: int
    title: str
    price: float
    description: str | None = None
    stock_count: int
    category_name: str


class ProductListOut(BaseModel):
    total: int
    limit: int
    offset: int
    results: list[ProductOut]


class RegisterIn(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9._-]+$")
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        if not PASSWORD_PATTERN.match(value):
            raise ValueError(
                "Пароль должен содержать строчную и заглавную буквы, "
                "цифру и специальный символ"
            )
        return value


class LoginIn(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=72)


class RefreshIn(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class RoleUpdateIn(BaseModel):
    role: str = Field(..., pattern=r"^(admin|manager|user)$")


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    role: str


class UserListOut(BaseModel):
    total: int
    results: list[UserOut]


@router.get("/categories")
async def list_categories():
    return await crud.get_categories()


@router.get("/products", response_model=ProductListOut)
async def list_products(
    category_id: int | None = Query(None, gt=0),
    tag_id: int | None = Query(None, gt=0),
    search: str | None = Query(None, min_length=1, max_length=200),
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(
            status_code=422,
            detail="min_price не может быть больше max_price",
        )
    return await crud.get_products(
        category_id=category_id,
        tag_id=tag_id,
        search=search,
        min_price=min_price,
        max_price=max_price,
        limit=limit,
        offset=offset,
    )


@router.get("/products/{product_id}")
async def get_product(product_id: int):
    if product_id <= 0:
        raise HTTPException(status_code=422, detail="product_id должен быть положительным")
    product = await crud.get_product_by_id(product_id)
    if product is None:
        raise NotFoundError(f"Товар с id={product_id} не найден")
    return product


@router.post("/products", status_code=201)
async def create_product(
    payload: ProductCreateIn,
    user: dict = Depends(require_roles("manager", "admin")),
):
    product_id = await crud.create_product(
        category_id=payload.category_id,
        title=payload.title,
        price=payload.price,
        description=payload.description,
        stock_count=payload.stock_count,
    )
    return {"product_id": product_id, "status": "created"}


@router.put("/products/{product_id}")
async def update_product(
    product_id: int,
    payload: ProductCreateIn,
    user: dict = Depends(require_roles("manager", "admin")),
):
    return await crud.update_product(
        product_id=product_id,
        category_id=payload.category_id,
        title=payload.title,
        price=payload.price,
        description=payload.description,
        stock_count=payload.stock_count,
    )


@router.delete("/products/{product_id}")
async def delete_product(
    product_id: int,
    user: dict = Depends(require_roles("admin")),
):
    await crud.delete_product(product_id)
    return {"deleted": True, "id": product_id}


@router.post("/orders", status_code=201)
async def create_order(payload: OrderCreateIn):
    order_id = await crud.create_order(
        customer_name=payload.customer_name,
        customer_email=str(payload.customer_email) if payload.customer_email else None,
        items=[item.model_dump() for item in payload.items],
    )
    return {"order_id": order_id, "status": "created"}


@router.post("/auth/register", status_code=201, response_model=UserOut)
async def register(payload: RegisterIn):
    user = await crud.create_user(
        username=payload.username,
        email=str(payload.email),
        password_hash=hash_password(payload.password),
        role="user",
    )
    return user


@router.post("/auth/login", response_model=TokenOut)
async def login(payload: LoginIn):
    if is_locked(payload.username):
        raise HTTPException(
            status_code=429,
            detail="Слишком много неудачных попыток входа, повторите через 5 минут",
        )

    user = await crud.get_user_by_username(payload.username)

    if user is None or not verify_password(payload.password, user["password_hash"]):
        register_failure(payload.username)
        raise UnauthorizedError("Неверное имя пользователя или пароль")

    reset_failures(payload.username)

    return TokenOut(
        access_token=create_access_token(user),
        refresh_token=create_refresh_token(user),
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/auth/refresh", response_model=TokenOut)
async def refresh(payload: RefreshIn):
    claims = decode_token(payload.refresh_token, "refresh")
    user = await crud.get_user_by_id(int(claims["sub"]))

    if user is None:
        raise UnauthorizedError("Пользователь не найден")

    return TokenOut(
        access_token=create_access_token(user),
        refresh_token=create_refresh_token(user),
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/auth/me", response_model=UserOut)
async def me(user: dict = Depends(get_current_user)):
    current = await crud.get_user_by_id(int(user["sub"]))
    if current is None:
        raise UnauthorizedError("Пользователь не найден")
    return current


@router.get("/users", response_model=UserListOut)
async def list_users(user: dict = Depends(require_roles("admin"))):
    users = await crud.list_users()
    return {"total": len(users), "results": users}


@router.patch("/users/{user_id}/role", response_model=UserOut)
async def change_role(
    user_id: int,
    payload: RoleUpdateIn,
    user: dict = Depends(require_roles("admin")),
):
    if int(user["sub"]) == user_id:
        raise ForbiddenError("Нельзя изменить собственную роль")

    return await crud.update_user_role(user_id, payload.role)
