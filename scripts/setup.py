"""Bootstrap a local Funding Finder development environment."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path


def setup_project(root: Path) -> Path:
    """Create the project venv, install dependencies, and seed .env if needed."""
    venv_dir = root / ".venv"
    if not venv_dir.exists():
        venv.EnvBuilder(with_pip=True).create(venv_dir)

    if os.name == "nt":
        python = venv_dir / "Scripts" / "python.exe"
    else:
        python = venv_dir / "bin" / "python"

    env_file = root / ".env"
    if not env_file.exists():
        shutil.copyfile(root / ".env.example", env_file)
        print("Created .env from .env.example.")
    else:
        print("Keeping existing .env.")

    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "-r",
            str(root / "requirements.txt"),
        ],
        cwd=root,
        check=True,
    )
    return python


def main() -> int:
    if sys.version_info < (3, 11):
        print("Python 3.11 or newer is required.", file=sys.stderr)
        return 1

    root = Path(__file__).resolve().parents[1]
    python = setup_project(root)
    print("\nSetup complete. Add your OPENROUTER_API_KEY to .env before running the app.")
    print(f"Run the app with: {python} app.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
