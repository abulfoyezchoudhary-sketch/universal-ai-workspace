from __future__ import annotations

import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..schemas import ApplicationDefinition
from ..security.policy_engine import PolicyViolationError, SecurityPolicyEngine


class DesktopControlService:
    """
    Desktop application discovery & safe controlled execution foundation (Part 7).
    Prefers official CLIs / scripting interfaces over brittle raw coordinate clicks.
    """

    def __init__(self, policy: SecurityPolicyEngine) -> None:
        self.policy = policy
        self.active_processes: Dict[str, subprocess.Popen] = {}

    def discover_applications(self, force_refresh: bool = False) -> List[ApplicationDefinition]:
        if hasattr(self, "_apps_cache") and self._apps_cache is not None and not force_refresh:
            return self._apps_cache

        import sys
        now = datetime.now(timezone.utc).isoformat()
        specs = [
            ("ffmpeg", "FFmpeg Media Engine", ["ffmpeg"], "cli", ["media.inspect", "media.convert", "media.assemble"], "CLI media processing only; not a visual NLE."),
            ("chromium", "Chromium Browser", ["chromium", "chromium-browser", "google-chrome", "chrome"], "browser_controlled", ["browser.navigate", "browser.interact", "browser.screenshot"], "Requires user login in isolated profile."),
            ("python3", "Python Runtime", ["python3", "python"], "cli", ["code.test", "script.run"], "Sandboxed to approved project directory."),
            ("node", "Node.js Runtime", ["node"], "cli", ["code.build", "frontend.dev"], "Sandboxed to approved project directory."),
            ("git", "Git Version Control", ["git"], "cli", ["repo.inspect", "repo.diff"], "Read-only by default unless approved."),
            ("blender", "Blender 3D / Compositor", ["blender"], "scripting_api", ["3d.render", "video.sequence"], "Available when Blender is installed."),
            ("vscode", "Visual Studio Code", ["code"], "cli", ["editor.open"], "Requires VS Code CLI on PATH."),
        ]
        found: List[ApplicationDefinition] = []
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        for app_id, name, bins, adapter, caps, lim in specs:
            exe = ""
            for b in bins:
                p = shutil.which(b)
                if p:
                    exe = p
                    break
            ver = "not_installed"
            if exe:
                ver = "installed"
                # On Windows, never spawn subprocesses during passive discovery (prevents CMD/Node/Chrome popups)
                if sys.platform != "win32":
                    try:
                        flag = "-version" if app_id == "ffmpeg" else "--version"
                        res = subprocess.run(
                            [exe, flag],
                            capture_output=True,
                            text=True,
                            timeout=3,
                            creationflags=no_win,
                        )
                        line = (res.stdout or res.stderr).strip().splitlines()[0]
                        if line:
                            ver = line[:90]
                    except Exception:
                        pass
            found.append(
                ApplicationDefinition(
                    application_id=app_id,
                    name=name,
                    executable=exe,
                    version=ver,
                    adapter_type=adapter,  # type: ignore[arg-type]
                    permissions=["desktop.inspect"],
                    capabilities=caps,
                    available=bool(exe),
                    limitations=lim,
                    last_verified_at=now,
                )
            )
        self._apps_cache = found
        return found

    def launch_controlled_app(
        self,
        application_id: str,
        args: List[str],
        working_dir: Path,
    ) -> Dict[str, Any]:
        """Launch a previously discovered application safely and verify process status."""
        self.policy.assert_not_emergency_stopped()
        apps = {a.application_id: a for a in self.discover_applications()}
        app = apps.get(application_id)
        if not app or not app.available:
            raise PolicyViolationError("APP_NOT_AVAILABLE", f"Application '{application_id}' is not installed.")

        t0 = time.monotonic()
        proc = subprocess.Popen(
            [app.executable, *args],
            cwd=str(working_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.active_processes[application_id] = proc
        return {
            "application_id": application_id,
            "pid": proc.pid,
            "executable": app.executable,
            "launch_status": "running" if proc.poll() is None else f"exited:{proc.returncode}",
            "duration_ms": round((time.monotonic() - t0) * 1000, 1),
        }

    def emergency_stop_all(self) -> int:
        self.policy.trigger_emergency_stop()
        stopped = 0
        for aid, proc in list(self.active_processes.items()):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except Exception:
                    proc.kill()
                stopped += 1
            self.active_processes.pop(aid, None)
        return stopped
