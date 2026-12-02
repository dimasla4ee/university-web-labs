import asyncpg
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
import logging


logger = logging.getLogger(__name__)
logger = logging.getLogger(__name__)
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv()


DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "192.168.56.3"),
    "port": int(os.environ.get("DB_PORT", 5432)),
    "database": os.environ.get("DB_NAME", "cinema_db"),
    "user": os.environ.get("DB_USER", "cinema_app"),
    "password": os.environ["DB_PASSWORD"],
}
DB_CONNECT_TIMEOUT = int(os.getenv("DB_CONNTECT_TIMEOUT", 5))
MIN_CONNECTIONS = 2
MAX_CONNECTIONS = 10


class Database:
    pool: asyncpg.Pool = None

    @classmethod
    async def connect(cls):
        try:
            cls.pool = await asyncio.wait_for (
                asyncpg.create_pool(
                    min_size=MIN_CONNECTIONS,
                    max_size=MAX_CONNECTIONS,
                    timeout=DB_CONNECT_TIMEOUT,
                    **DB_CONFIG
                ),
                timeout=DB_CONNECT_TIMEOUT + 2
            )
            logger.info(
                "PostgreSQL pool created: host=%s db=%s min=%d max=%d",
                DB_CONFIG["host"], DB_CONFIG["database"], 2, 10,
            )
        except Exception as e:
            logger.critical(
                "PostgreSQL connection pool failed to create: %s", e,
                exc_info=True,
            )
            raise


    @classmethod
    async def disconnect(cls):
        if cls.pool:
            try:
                await cls.pool.close()
                logger.info("PostgreSQL connection pool was closed")
            except Exception as e:
                logger.critical(
                    "Failed to create PostgreSQL connection pool: %s", e,
                    exc_info=True,
                )

                
            try:
                await cls.pool.close()
                logger.info("PostgreSQL connection pool was closed")
            except Exception as e:
                logger.critical(
                    "Failed to create PostgreSQL connection pool: %s", e,
                    exc_info=True,
                )


db = Database()
