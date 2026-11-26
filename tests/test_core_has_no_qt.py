"""core/ must stay importable without PySide6."""
import subprocess
import sys


def test_core_imports_without_qt():
    code = ("import sys, importlib, pkgutil\n"
            "class Block:\n"
            "    def find_spec(self, name, path=None, target=None):\n"
            "        if name.split('.')[0] == 'PySide6': raise ImportError('Qt blocked')\n"
            "sys.meta_path.insert(0, Block())\n"
            "import stagebox.core as c\n"
            "for i in pkgutil.walk_packages(c.__path__, 'stagebox.core.'): importlib.import_module(i.name)\n")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
