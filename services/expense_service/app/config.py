import os

DEFAULT_DATABASE_URL = "postgresql+psycopg://expenses:expenses@localhost:5434/expenses"


def normalize_database_url(url: str) -> str:
    """Use the psycopg (v3) driver for plain postgresql:// URLs."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Config:
    SQLALCHEMY_DATABASE_URI = normalize_database_url(
        os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    )
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # gRPC address of the User Service (AuthService)
    USER_SERVICE_GRPC_TARGET = os.getenv("USER_SERVICE_GRPC_TARGET", "localhost:50051")
    USER_SERVICE_GRPC_TIMEOUT = float(os.getenv("USER_SERVICE_GRPC_TIMEOUT", "3"))
