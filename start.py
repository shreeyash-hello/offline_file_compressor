"""Create the local environment when needed, then launch the application."""

from __future__ import annotations

import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_DIRECTORY = ROOT / ".venv"


def _venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIRECTORY / "Scripts" / "python.exe"
    return VENV_DIRECTORY / "bin" / "python"


def _dependencies_are_ready(python: Path) -> bool:
    if not python.exists():
        return False
    check = subprocess.run(
        [
            str(python),
            "-c",
            "import flask, PIL, pypdf, pypdfium2",
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return check.returncode == 0


def main() -> int:
    python = _venv_python()
    if not python.exists():
        print("First run: creating an isolated Python environment…")
        venv.EnvBuilder(with_pip=True).create(VENV_DIRECTORY)

    if not _dependencies_are_ready(python):
        print("First run: installing the open-source dependencies…")
        print("An internet connection is required for this one step.\n")
        install = subprocess.run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "-r",
                str(ROOT / "requirements.txt"),
            ],
            cwd=ROOT,
            check=False,
        )
        if install.returncode != 0:
            print("\nDependency installation failed. Check the message above and try again.")
            return install.returncode

    try:
        return subprocess.call([str(python), str(ROOT / "app.py")], cwd=ROOT)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
