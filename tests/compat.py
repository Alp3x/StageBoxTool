"""All names from the stagebox package in one namespace, like the old single file."""
import importlib
import pkgutil
from types import SimpleNamespace

import stagebox


def load() -> SimpleNamespace:
    ns = {}
    for info in pkgutil.walk_packages(stagebox.__path__, "stagebox."):
        mod = importlib.import_module(info.name)
        ns.update({k: v for k, v in vars(mod).items() if not k.startswith("__")})
    return SimpleNamespace(**ns)
