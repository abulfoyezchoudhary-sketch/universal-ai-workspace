from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import websockets

from ..schemas import BrowserProfile
from ..security.policy_engine import PolicyViolationError, SecurityPolicyEngine


class BrowserAutomationError(RuntimeError):
    def __init__(self, category: str, message: str) -> None:
        super().__init__(message)
        self.category = category


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


_BROWSER_CACHE: Optional[List[Dict[str, str]]] = None


def detect_installed_browsers(force_refresh: bool = False) -> List[Dict[str, str]]:
    """Detect real installed browsers cleanly without spawning visible Windows popups."""
    global _BROWSER_CACHE
    if _BROWSER_CACHE is not None and not force_refresh:
        return _BROWSER_CACHE

    import sys
    candidates = [
        ("chromium", ["chromium", "chromium-browser"]),
        (
            "chrome",
            [
                "google-chrome",
                "chrome",
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            ],
        ),
        (
            "edge",
            [
                "microsoft-edge",
                "msedge",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            ],
        ),
        ("firefox", ["firefox", r"C:\Program Files\Mozilla Firefox\firefox.exe"]),
        ("brave", ["brave-browser", "brave", r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"]),
    ]
    found: List[Dict[str, str]] = []
    seen_paths = set()
    no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    for btype, names in candidates:
        for name in names:
            path = shutil.which(name) or (name if os.path.exists(name) else None)
            if path and path not in seen_paths:
                seen_paths.add(path)
                ver = "installed"
                # On Windows, running chrome.exe/msedge.exe --version launches a browser window!
                # Only probe --version on non-Windows OSes.
                if sys.platform != "win32":
                    try:
                        res = subprocess.run(
                            [path, "--version"],
                            capture_output=True,
                            text=True,
                            timeout=3,
                            creationflags=no_win,
                        )
                        if res.returncode == 0 and res.stdout.strip():
                            ver = res.stdout.strip().splitlines()[0]
                    except Exception:
                        pass
                found.append({"browser_type": btype, "executable_path": path, "version": ver})
                break

    _BROWSER_CACHE = found
    return found


class LiveCDPSession:
    """
    Real Chromium/Chrome/Edge browser session controlled via native Chrome DevTools Protocol (CDP).
    Uses an isolated user-data-dir profile. Never reads cookies, passwords, or auth tokens.
    """

    def __init__(self, profile: BrowserProfile, proc: subprocess.Popen, port: int, ws_url: str) -> None:
        self.profile = profile
        self.proc = proc
        self.port = port
        self.ws_url = ws_url
        self._msg_id = 0

    def is_alive(self) -> bool:
        return self.proc.poll() is None

    async def send_cdp(self, method: str, params: Optional[Dict[str, Any]] = None, timeout: float = 15.0) -> Dict[str, Any]:
        if not self.is_alive():
            raise BrowserAutomationError("BROWSER_CLOSED", "Browser window was closed during the task.")
        self._msg_id += 1
        req_id = self._msg_id
        payload = {"id": req_id, "method": method, "params": params or {}}
        try:
            async with websockets.connect(self.ws_url, open_timeout=8, close_timeout=4, max_size=16 * 1024 * 1024) as ws:
                await ws.send(json.dumps(payload))
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    raw = await asyncio.wait_for(ws.recv(), timeout=max(0.5, deadline - time.monotonic()))
                    data = json.loads(raw)
                    if data.get("id") == req_id:
                        if "error" in data:
                            raise BrowserAutomationError("CDP_ERROR", str(data["error"]))
                        return data.get("result", {})
                raise BrowserAutomationError("TIMEOUT", f"CDP command timed out: {method}")
        except BrowserAutomationError:
            raise
        except Exception as exc:
            if not self.is_alive():
                raise BrowserAutomationError("BROWSER_CLOSED", "Browser process terminated unexpectedly.") from exc
            raise BrowserAutomationError("CDP_TRANSPORT_ERROR", f"Browser communication failed: {exc}") from exc


class BrowserManager:
    """
    Manages detected browsers, isolated automation profiles, live CDP sessions,
    semantic DOM observations, screenshots, downloads, and prompt-injection checks.
    """

    def __init__(self, profiles_root: Path, policy: SecurityPolicyEngine) -> None:
        self.profiles_root = profiles_root
        self.profiles_root.mkdir(parents=True, exist_ok=True)
        self.policy = policy
        self.sessions: Dict[str, LiveCDPSession] = {}

    def create_profile(
        self,
        profile_id: str,
        browser_type: str,
        user_label: str,
        allowed_domains: List[str],
        custom_profile_path: Optional[Path] = None,
        executable_override: Optional[str] = None,
    ) -> BrowserProfile:
        installed = detect_installed_browsers()
        match = next((b for b in installed if b["browser_type"] == browser_type), None)
        exe = executable_override if executable_override is not None else (match["executable_path"] if match else "")
        if not exe or not os.path.exists(exe):
            raise BrowserAutomationError(
                "BROWSER_NOT_INSTALLED",
                f"Selected browser '{browser_type}' is not installed or executable was not found.",
            )

        prof_dir = custom_profile_path if custom_profile_path is not None else (self.profiles_root / profile_id)
        try:
            prof_dir.mkdir(parents=True, exist_ok=True)
            probe = prof_dir / ".profile_write_check"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
        except Exception as exc:
            raise BrowserAutomationError(
                "PROFILE_CREATE_FAILED",
                f"Cannot create or write isolated browser profile at '{prof_dir}': {exc}",
            ) from exc

        return BrowserProfile(
            profile_id=profile_id,
            browser_type=browser_type,
            executable_path=exe,
            profile_path=str(prof_dir.resolve()),
            user_label=user_label,
            persistent_session=True,
            allowed_domains=allowed_domains,
            status="closed",
        )

    async def launch_profile(self, profile: BrowserProfile, headless: bool = False) -> BrowserProfile:
        self.policy.assert_not_emergency_stopped()
        if not os.path.exists(profile.executable_path):
            raise BrowserAutomationError("BROWSER_NOT_INSTALLED", f"Executable not found: {profile.executable_path}")

        if profile.profile_id in self.sessions and self.sessions[profile.profile_id].is_alive():
            profile.status = "open"
            return profile

        port = _find_free_port()
        args = [
            profile.executable_path,
            f"--remote-debugging-port={port}",
            f"--user-data-dir={profile.profile_path}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-gpu",
            "--no-sandbox",
            "about:blank",
        ]
        if headless:
            args.insert(1, "--headless=new")

        proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        ws_url = ""
        deadline = time.monotonic() + 12.0
        async with httpx.AsyncClient(timeout=2.0) as client:
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise BrowserAutomationError("BROWSER_LAUNCH_FAILED", "Browser exited immediately on launch.")
                try:
                    resp = await client.get(f"http://127.0.0.1:{port}/json/list")
                    if resp.status_code == 200:
                        targets = resp.json()
                        page_target = next((t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")), None)
                        if page_target:
                            ws_url = page_target["webSocketDebuggerUrl"]
                            break
                except Exception:
                    pass
                await asyncio.sleep(0.25)

        if not ws_url:
            proc.terminate()
            raise BrowserAutomationError("BROWSER_LAUNCH_TIMEOUT", "Timed out waiting for browser DevTools endpoint.")

        session = LiveCDPSession(profile=profile, proc=proc, port=port, ws_url=ws_url)
        await session.send_cdp("Page.enable")
        await session.send_cdp("Runtime.enable")
        self.sessions[profile.profile_id] = session
        profile.status = "open"
        return profile

    async def navigate(self, profile: BrowserProfile, url: str) -> Dict[str, Any]:
        self.policy.assert_not_emergency_stopped()
        self.policy.validate_url_allowed(url, profile.allowed_domains)
        session = self.sessions.get(profile.profile_id)
        if not session or not session.is_alive():
            raise BrowserAutomationError("BROWSER_CLOSED", "Browser session is not open.")

        t0 = time.monotonic()
        await session.send_cdp("Page.navigate", {"url": url})
        await asyncio.sleep(0.6)
        obs = await self.observe_page(profile)
        if str(obs.get("url", "")).startswith("chrome-error://"):
            raise BrowserAutomationError("NAVIGATION_BLOCKED", f"Browser blocked or failed to load {url}: {obs.get('visibleText', '')[:120]}")
        profile.active_url = obs["url"]
        return {
            "success": True,
            "final_url": obs["url"],
            "title": obs["title"],
            "observation": obs,
            "duration_ms": round((time.monotonic() - t0) * 1000, 1),
        }

    async def observe_page(self, profile: BrowserProfile) -> Dict[str, Any]:
        session = self.sessions.get(profile.profile_id)
        if not session or not session.is_alive():
            raise BrowserAutomationError("BROWSER_CLOSED", "Browser window was closed during observation.")

        js = """
        (() => {
          const buttons = Array.from(document.querySelectorAll('button, a[download], input[type="submit"]')).map(el => ({
            tag: el.tagName.toLowerCase(),
            id: el.id || '',
            text: (el.innerText || el.value || '').trim().slice(0, 80)
          }));
          const inputs = Array.from(document.querySelectorAll('input, textarea')).map(el => ({
            tag: el.tagName.toLowerCase(),
            id: el.id || '',
            type: el.type || 'text',
            name: el.name || ''
          }));
          return JSON.stringify({
            url: window.location.href,
            title: document.title,
            visibleText: (document.body ? document.body.innerText : '').slice(0, 2000),
            buttons,
            inputs
          });
        })()
        """
        res = await session.send_cdp("Runtime.evaluate", {"expression": js, "returnByValue": True})
        raw_val = res.get("result", {}).get("value", "{}")
        parsed = json.loads(raw_val)
        injection_check = self.policy.inspect_untrusted_text(parsed.get("visibleText", ""))
        parsed["security_inspection"] = injection_check
        return parsed

    async def fill_and_click(
        self,
        profile: BrowserProfile,
        input_selector: str,
        value: str,
        button_selector: str,
    ) -> Dict[str, Any]:
        self.policy.assert_not_emergency_stopped()
        session = self.sessions.get(profile.profile_id)
        if not session or not session.is_alive():
            raise BrowserAutomationError("BROWSER_CLOSED", "Browser window was closed before interaction.")

        js = f"""
        (() => {{
          const inp = document.querySelector({json.dumps(input_selector)});
          if (!inp) return JSON.stringify({{ ok: false, error: 'INPUT_NOT_FOUND', selector: {json.dumps(input_selector)} }});
          inp.value = {json.dumps(value)};
          inp.dispatchEvent(new Event('input', {{ bubbles: true }}));
          inp.dispatchEvent(new Event('change', {{ bubbles: true }}));
          const btn = document.querySelector({json.dumps(button_selector)});
          if (!btn) return JSON.stringify({{ ok: false, error: 'BUTTON_NOT_FOUND', selector: {json.dumps(button_selector)} }});
          btn.click();
          return JSON.stringify({{ ok: true, clickedText: (btn.innerText || btn.value || '').trim() }});
        }})()
        """
        res = await session.send_cdp("Runtime.evaluate", {"expression": js, "returnByValue": True})
        out = json.loads(res.get("result", {}).get("value", "{}"))
        if not out.get("ok"):
            err_code = out.get("error", "ELEMENT_NOT_FOUND")
            raise BrowserAutomationError(
                err_code,
                f"Target UI element could not be identified (possible layout change): {out.get('selector')}",
            )
        await asyncio.sleep(0.35)
        return out

    async def capture_screenshot(self, profile: BrowserProfile, output_png: Path) -> Path:
        session = self.sessions.get(profile.profile_id)
        if not session or not session.is_alive():
            raise BrowserAutomationError("BROWSER_CLOSED", "Cannot capture screenshot; browser is closed.")
        res = await session.send_cdp("Page.captureScreenshot", {"format": "png"})
        b64 = res.get("data", "")
        if not b64:
            raise BrowserAutomationError("SCREENSHOT_FAILED", "Empty screenshot payload from browser.")
        output_png.parent.mkdir(parents=True, exist_ok=True)
        output_png.write_bytes(base64.b64decode(b64))
        return output_png

    async def download_from_page_link(self, profile: BrowserProfile, link_selector: str, dest_path: Path) -> Path:
        session = self.sessions.get(profile.profile_id)
        if not session or not session.is_alive():
            raise BrowserAutomationError("BROWSER_CLOSED", "Browser is closed.")
        js = f"""
        (() => {{
          const a = document.querySelector({json.dumps(link_selector)});
          return a ? a.href : '';
        }})()
        """
        res = await session.send_cdp("Runtime.evaluate", {"expression": js, "returnByValue": True})
        href = res.get("result", {}).get("value", "")
        if not href:
            raise BrowserAutomationError("DOWNLOAD_LINK_MISSING", f"Download link not found for selector: {link_selector}")
        self.policy.validate_url_allowed(href, profile.allowed_domains)
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(href)
                if r.status_code != 200 or not r.content:
                    raise BrowserAutomationError("DOWNLOAD_FAILED", f"Download returned HTTP {r.status_code}.")
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                dest_path.write_bytes(r.content)
                return dest_path
        except BrowserAutomationError:
            raise
        except Exception as exc:
            raise BrowserAutomationError("DOWNLOAD_FAILED", f"Download failed: {exc}") from exc

    async def close_profile(self, profile_id: str) -> None:
        session = self.sessions.pop(profile_id, None)
        if session and session.is_alive():
            session.proc.terminate()
            try:
                session.proc.wait(timeout=3)
            except Exception:
                session.proc.kill()

    async def close_all(self) -> None:
        for pid in list(self.sessions.keys()):
            await self.close_profile(pid)
