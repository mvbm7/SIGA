import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
origin = os.getenv("SIGA_ORIGIN", "http://127.0.0.1:5173")
demo = os.getenv("SIGA_DEMO", "false").lower() == "true"
database_url = URL.create(
    "postgresql+psycopg",
    username=os.getenv("SIGA_DB_USER", "siga_user"),
    password=os.getenv("SIGA_DB_PASSWORD"),
    host=os.getenv("SIGA_DB_HOST", "localhost"),
    port=int(os.getenv("SIGA_DB_PORT", "5432")),
    database=os.getenv("SIGA_DB_NAME", "siga"),
)
engine = create_engine(database_url, pool_pre_ping=True, hide_parameters=True)


def get_db():
    with Session(engine) as db:
        yield db
