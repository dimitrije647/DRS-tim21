"""Celery tasks.

Every module in this package is imported automatically, so ``@shared_task``
functions in a new module (e.g. tasks/reports.py) are registered with the
worker without editing this file. Conventions: docs/BACKGROUND_TASKS.md.
"""

from app.utils.discovery import import_submodules

import_submodules(__name__)
