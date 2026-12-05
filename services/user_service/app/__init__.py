from flask import Flask

from app.cli import register_cli
from app.config import Config
from app.errors import register_error_handlers
from app.extensions import db, jwt, migrate
from app.logging_config import configure_logging
from app.request_logging import register_request_logging
from app.routes.auth import auth_bp
from app.routes.health import health_bp
from app.routes.users import users_bp
from app.telemetry import init_telemetry, instrument_app

SERVICE_NAME = "user-service"


def create_app(config_overrides: dict | None = None) -> Flask:
    """Application factory of the User Service."""
    configure_logging(SERVICE_NAME)
    telemetry = init_telemetry(SERVICE_NAME)

    app = Flask(__name__)
    # Keep JSON keys in the declared order instead of sorting them
    app.json.sort_keys = False

    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    # Make sure models are registered in the metadata (migrations, create_all)
    from app import models  # noqa: F401

    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    register_error_handlers(app)
    register_cli(app)
    register_request_logging(app)

    if telemetry:
        with app.app_context():
            instrument_app(app, db.engine)
    return app
