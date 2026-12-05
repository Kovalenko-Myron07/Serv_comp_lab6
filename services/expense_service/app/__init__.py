from flask import Flask

from app.auth_client import AuthClient
from app.config import Config
from app.errors import register_error_handlers
from app.extensions import db, migrate
from app.logging_config import configure_logging
from app.request_logging import register_request_logging
from app.routes.accounts import accounts_bp
from app.routes.categories import categories_bp
from app.routes.health import health_bp
from app.routes.records import records_bp
from app.routes.rpc import rpc_bp
from app.telemetry import init_telemetry, instrument_app, instrument_grpc_client

SERVICE_NAME = "expense-service"


def create_app(config_overrides: dict | None = None) -> Flask:
    """Application factory of the Expense Service."""
    configure_logging(SERVICE_NAME)
    telemetry = init_telemetry(SERVICE_NAME)
    if telemetry:
        # before the gRPC channel to the User Service is created
        instrument_grpc_client()

    app = Flask(__name__)
    # Keep JSON keys in the declared order instead of sorting them
    app.json.sort_keys = False

    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    db.init_app(app)
    migrate.init_app(app, db)
    # Make sure models are registered in the metadata (migrations, create_all)
    from app import models  # noqa: F401

    # gRPC client of the User Service (tests replace it with a fake)
    app.extensions["auth_client"] = app.config.get("AUTH_CLIENT") or AuthClient(
        app.config["USER_SERVICE_GRPC_TARGET"],
        timeout=app.config["USER_SERVICE_GRPC_TIMEOUT"],
    )

    app.register_blueprint(health_bp)
    app.register_blueprint(categories_bp)
    app.register_blueprint(accounts_bp)
    app.register_blueprint(records_bp)
    app.register_blueprint(rpc_bp)
    register_error_handlers(app)
    register_request_logging(app)

    if telemetry:
        with app.app_context():
            instrument_app(app, db.engine)
    return app
