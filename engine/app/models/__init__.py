"""SQLAlchemy models.

Every module in this package is imported automatically (app/utils/discovery.py),
so Flask-Migrate sees new models without editing this file. Import models from
their own module, e.g. ``from app.models.user import User``.

After adding or changing a model, follow the migration rule in docs/DEPENDENCIES.md:

    docker compose exec engine flask db migrate -m "add catch_records table"
    docker compose exec engine flask db upgrade
"""

from app.utils.discovery import import_submodules

import_submodules(__name__)
