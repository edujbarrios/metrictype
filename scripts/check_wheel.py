"""Install the built wheel away from the editable checkout and smoke-test it."""
from pathlib import Path
import subprocess
import sys
import tempfile
import venv

wheel, = Path("dist").glob("*.whl")
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    venv.EnvBuilder(with_pip=True).create(root / "env")
    python = root / "env" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    subprocess.run([str(python), "-m", "pip", "install", "--no-deps", str(wheel.resolve())], check=True, cwd=root)
    subprocess.run([str(python), "-m", "metrictype", "--version"], check=True, cwd=root)
    for kind in ("metric", "collection", "contract"):
        subprocess.run([str(python), "-m", "metrictype", "schema", "--kind", kind], check=True, cwd=root, stdout=subprocess.DEVNULL)
