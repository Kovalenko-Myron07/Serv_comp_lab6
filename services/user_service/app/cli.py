"""Flask CLI commands: flask --app app.wsgi create-admin / set-role."""

import click
from flask import Flask
from sqlalchemy import select

from app.auth import hash_password
from app.extensions import db
from app.models import ROLE_ADMIN, ROLES, User


def register_cli(app: Flask) -> None:
    @app.cli.command("create-admin")
    @click.argument("name", envvar="ADMIN_NAME")
    @click.argument("password", envvar="ADMIN_PASSWORD")
    def create_admin(name: str, password: str) -> None:
        """Create an admin (or give the admin role to an existing user)."""
        user = db.session.scalar(select(User).where(User.name == name))
        if user is None:
            user = User(name=name, password_hash=hash_password(password))
            db.session.add(user)
            click.echo(f"Admin '{name}' created")
        else:
            click.echo(f"User '{name}' already exists, role set to admin")
        user.role = ROLE_ADMIN
        db.session.commit()

    @app.cli.command("set-role")
    @click.argument("name")
    @click.argument("role", type=click.Choice(ROLES))
    def set_role(name: str, role: str) -> None:
        """Change the role of a user: flask set-role <name> <user|auditor|admin>."""
        user = db.session.scalar(select(User).where(User.name == name))
        if user is None:
            raise click.ClickException(f"User '{name}' not found")
        user.role = role
        db.session.commit()
        click.echo(f"User '{name}' now has role '{role}'")
