"""Automatic import of feature modules.

Every module placed in app/models, app/routes, app/sockets or app/tasks is
imported automatically, so adding a feature never requires editing a shared
"registry" file (a common source of Git conflicts). Modules whose names start
with an underscore are skipped.
"""

import importlib
import pkgutil
from types import ModuleType


def import_submodules(package_name: str) -> list[ModuleType]:
    package = importlib.import_module(package_name)
    modules = []
    for info in sorted(pkgutil.iter_modules(package.__path__), key=lambda item: item.name):
        if info.name.startswith("_"):
            continue
        modules.append(importlib.import_module(f"{package_name}.{info.name}"))
    return modules
