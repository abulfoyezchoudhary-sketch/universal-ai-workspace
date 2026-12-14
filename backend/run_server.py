"""Standalone PyInstaller entry point for Universal Autonomous AI Workspace backend."""
from __future__ import annotations

import os
import sys
import uvicorn

# Ensure project root is importable both in source mode and PyInstaller frozen mode
if not getattr(sys, "frozen", False):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)

from backend.api.server import app  # noqa: E402


def main() -> None:
    port = int(os.environ.get("WORKSPACE_PORT", "8780"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
