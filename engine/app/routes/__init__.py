"""HTTP blueprints.

Every module in this package that defines a module-level ``bp`` Blueprint is
registered automatically. Give each blueprint its own URL prefix under /api:

    bp = Blueprint("locations", __name__, url_prefix="/api/locations")
"""

from flask import Blueprint, Flask

from app.utils.discovery import import_submodules


def register_blueprints(app: Flask) -> None:
    for module in import_submodules(__name__):
        blueprint = getattr(module, "bp", None)
        if isinstance(blueprint, Blueprint):
            app.register_blueprint(blueprint)
