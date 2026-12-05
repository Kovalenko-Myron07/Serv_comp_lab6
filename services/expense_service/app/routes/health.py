from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify
from sqlalchemy import text

from app.extensions import db

health_bp = Blueprint("health", __name__)


def utc_now() -> str:
    """Current UTC time in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


@health_bp.get("/healthz/live")
def liveness_check():
    """Liveness probe: the application process is running."""
    return jsonify({"status": "alive", "timestamp": utc_now()}), 200


@health_bp.get("/healthz/ready")
def readiness_check():
    """Readiness probe: the service can reach its database."""
    try:
        db.session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - any DB failure means "not ready"
        current_app.logger.exception("Database is not reachable")
        db.session.rollback()
        body = {
            "status": "not_ready",
            "database": "unavailable",
            "timestamp": utc_now(),
        }
        return jsonify(body), 503
    # The User Service is reported, but does not affect readiness: reads that
    # need no authentication (healthz) keep working while it restarts
    user_service = current_app.extensions["auth_client"].ping()
    body = {
        "status": "ready",
        "database": "ok",
        "user_service": "ok" if user_service else "unavailable",
        "timestamp": utc_now(),
    }
    return jsonify(body), 200
