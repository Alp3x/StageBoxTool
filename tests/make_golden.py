"""Record tests/golden.json.

    python -m tests.make_golden             # from the original single file (legacy/)
    python -m tests.make_golden --package   # from the package, after an intentional behaviour change
"""
import importlib.util
import json
import pathlib
import sys

from PySide6.QtCore import QCoreApplication

from tests.golden_lib import compute

app = QCoreApplication([])
if "--package" in sys.argv:
    from tests.compat import load
    m = load()
else:
    spec = importlib.util.spec_from_file_location("sbm_orig", "legacy/stagebox_manager_original.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
res = compute(m)
pathlib.Path("tests/golden.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=str))
print("roundtrip:", res["roundtrip_equal"], "| problems:", res["problems"])
