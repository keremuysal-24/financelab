import os

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    """Parent class for all ORM models."""


def get_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set (see .env.example)")
    return url


def get_engine() -> Engine:
    return create_engine(get_url())


def get_sessionmaker() -> sessionmaker:
    return sessionmaker(get_engine())
