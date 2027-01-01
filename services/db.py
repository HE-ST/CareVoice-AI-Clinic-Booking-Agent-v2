import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv(".env.local")

INDIA_TZ = ZoneInfo("Asia/Kolkata")


def get_database_url():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is missing from .env.local")
    return database_url
