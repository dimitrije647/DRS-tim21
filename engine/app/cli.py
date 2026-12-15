"""Development-only Flask CLI commands.

    docker compose exec engine flask seed-dev
    docker compose exec engine flask dev-token marko.author@example.com --minutes 30

Both refuse to run unless DEV_TOOLS_ENABLED is set (development/testing configs)
and APP_ENV is not production. There is no HTTP endpoint for either.
"""

from datetime import timedelta

import click
from flask import Flask, current_app
from flask.cli import with_appcontext
from sqlalchemy import select

from app.extensions import db
from app.models.user import User, normalize_email


def _require_dev_tools(command: str) -> None:
    env_name = current_app.config.get("ENV_NAME")
    if not current_app.config.get("DEV_TOOLS_ENABLED") or env_name == "production":
        raise click.ClickException(
            f"'{command}' is a development-only command and is disabled when APP_ENV={env_name}."
        )


@click.command("seed-dev")
@with_appcontext
def seed_dev_command() -> None:
    """Create development users, fish species and locations (idempotent)."""
    _require_dev_tools("seed-dev")
    from app.services.dev_seed import DEV_PASSWORD, seed_development_data

    result = seed_development_data()
    for table in ("users", "fish_species", "locations"):
        click.echo(f"{table:13} created: {result.created[table]}, already present: {result.existing[table]}")

    click.echo(f"\nDevelopment accounts (password for all: {DEV_PASSWORD}) — LOCAL USE ONLY")
    click.echo(f"{'id':>4}  {'role':7} email")
    for user in result.users:
        click.echo(f"{user.id:>4}  {user.role.value:7} {user.email}")

    click.echo("\nFishing locations")
    click.echo(f"{'id':>4}  {'lat':>10} {'lon':>11}  {'author':27} name")
    for location in result.locations:
        click.echo(
            f"{location.id:>4}  {float(location.latitude):>10.6f} {float(location.longitude):>11.6f}"
            f"  {location.author.email:27} {location.name}"
        )


@click.command("dev-token")
@click.argument("email")
@click.option("--minutes", default=30, show_default=True, type=int, help="Token lifetime.")
@with_appcontext
def dev_token_command(email: str, minutes: int) -> None:
    """Print a short-lived access token for an existing user (development only)."""
    _require_dev_tools("dev-token")
    from app.utils.auth import create_access_token_for

    maximum = current_app.config["DEV_TOKEN_MAX_MINUTES"]
    if not 1 <= minutes <= maximum:
        raise click.BadParameter(f"must be between 1 and {maximum}", param_hint="--minutes")
    user = db.session.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        raise click.ClickException(f"No user with email {email!r}. Run 'flask seed-dev' first?")
    click.echo(create_access_token_for(user, timedelta(minutes=minutes)))


def register_cli(app: Flask) -> None:
    app.cli.add_command(seed_dev_command)
    app.cli.add_command(dev_token_command)
