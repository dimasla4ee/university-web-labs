from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.exceptions import AppError
from app.database import db
from app.logging_config import setup_logging
from app.routes import router


logger = setup_logging()
app = FastAPI(title="Cinema App API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3})(:\d+)?",
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
    max_age=600,
)
app.include_router(router)


@app.get("/health", tags=["service"])
async def health():
    return {"status": "ok"}


@app.on_event("startup")
async def startup():
    logger.info("Application startup")
    await db.connect()


@app.on_event("shutdown")
async def shutdown():
    await db.disconnect()
    logger.info("Application shutdown")


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    logger.warning(
        "AppError at %s %s: status=%d detail=%s",
        request.method, request.url.path, exc.status_code, exc,
    )
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error(
        "Unhandled exception at %s %s: %s: %s",
        request.method, request.url.path, type(exc).__name__, exc,
        exc_info=True,
    )
    return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})