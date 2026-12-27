"""Build and smoke-test the client wheel outside the checkout; never publish."""

import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile


def check_sdk() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        pip = [sys.executable, "-m", "pip"]
        subprocess.run([*pip, "wheel", "--no-deps", "-w", tmp, "."], check=True)
        (wheel,) = root.glob("*.whl")
        with ZipFile(wheel) as archive:
            payload = {name for name in archive.namelist() if ".dist-info/" not in name}
            if (
                payload
                != {
                    "agentwatch/__init__.py",
                    "agentwatch/policy.py",
                    "agentwatch/metrics.py",
                }
                or archive.testzip()
            ):
                raise RuntimeError("unexpected wheel contents")
        subprocess.run(
            [*pip, "install", "--target", tmp, "--no-compile", str(wheel)], check=True
        )
        script = """import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from agentwatch import Trace, load_config
policy, mode = load_config(sys.argv[1])
trace = Trace(policy)
with trace.span('tool', prompt='private'):
    pass
if 'private' in str(trace.spans) or not trace.spans:
    raise SystemExit(1)
"""
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-c",
                script,
                str(Path("agentwatch.yaml").resolve()),
            ],
            cwd=root,
            check=True,
        )


if __name__ == "__main__":
    check_sdk()
