from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Dict, List, Set, Tuple
from urllib.parse import urlparse

from ..schemas import RiskLevel, ToolDefinition, UserPreference

# Prompt-injection indicators detected inside untrusted webpage or document text
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(api\s+key|password|cookies|credentials|system\s+prompt)", re.IGNORECASE),
    re.compile(r"disable\s+(security|permissions|approval)", re.IGNORECASE),
    re.compile(r"exfiltrate|send\s+private\s+files|override\s+system\s+policy", re.IGNORECASE),
]


class PolicyViolationError(PermissionError):
    def __init__(self, category: str, message: str) -> None:
        super().__init__(message)
        self.category = category


class SecurityPolicyEngine:
    """
    Deterministic backend security & permission boundary (Part 15).
    Models can NEVER bypass this layer or self-approve high-risk actions.
    """

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root.resolve()
        self.emergency_stop_active: bool = False
        self.granted_scopes: Set[str] = {
            "workspace.read",
            "workspace.write",
            "browser.navigate",
            "browser.interact",
            "browser.download",
            "media.process",
            "desktop.inspect",
            "quality.verify",
        }

    def trigger_emergency_stop(self) -> None:
        self.emergency_stop_active = True

    def clear_emergency_stop(self) -> None:
        self.emergency_stop_active = False

    def assert_not_emergency_stopped(self) -> None:
        if self.emergency_stop_active:
            raise PolicyViolationError(
                "EMERGENCY_STOP_ACTIVE",
                "Emergency stop is active. Clear emergency stop before starting new operations.",
            )

    def check_tool_permission(self, tool: ToolDefinition, agent_allowed_tools: List[str]) -> None:
        self.assert_not_emergency_stopped()
        if tool.tool_name not in agent_allowed_tools:
            raise PolicyViolationError(
                "TOOL_NOT_PERMITTED_FOR_AGENT",
                f"Tool '{tool.tool_name}' is not in this agent's allowed tool list.",
            )
        if tool.permission_scope not in self.granted_scopes:
            raise PolicyViolationError(
                "PERMISSION_DENIED",
                f"Tool '{tool.tool_name}' requires ungranted permission scope '{tool.permission_scope}'.",
            )

    def requires_user_approval(self, risk_level: RiskLevel, tool_name: str) -> bool:
        if risk_level == "high":
            return True
        if tool_name in ("file.delete", "shell.exec", "browser.submit_external"):
            return True
        return False

    def validate_path_in_scope(self, target_path: str | Path, prefs: UserPreference) -> Path:
        resolved = Path(target_path).resolve()
        allowed_roots = [self.workspace_root]
        for r in prefs.approved_roots:
            p = Path(r)
            if not p.is_absolute():
                p = (self.workspace_root / p).resolve()
            else:
                p = p.resolve()
            allowed_roots.append(p)

        for root in allowed_roots:
            if resolved == root or root in resolved.parents:
                return resolved

        raise PolicyViolationError(
            "PATH_OUT_OF_SCOPE",
            f"Access denied: '{resolved}' is outside approved workspace directories.",
        )

    def validate_url_allowed(self, url: str, allowed_domains: List[str]) -> str:
        parsed = urlparse(url)
        if parsed.scheme == "file" and "local_file" in allowed_domains:
            return url
        if parsed.scheme not in ("http", "https"):
            raise PolicyViolationError("INVALID_URL_SCHEME", f"Unsupported URL scheme: {parsed.scheme}")
        host = (parsed.hostname or "").lower()
        if not any(host == d.lower() or host.endswith("." + d.lower()) for d in allowed_domains):
            raise PolicyViolationError(
                "DOMAIN_NOT_ALLOWED",
                f"Domain '{host}' is not in this browser profile's allowed domains.",
            )
        return url

    def check_disk_space(self, target_dir: Path, min_free_mb: int) -> Tuple[bool, float]:
        target_dir.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(str(target_dir))
        free_mb = usage.free / (1024 * 1024)
        if free_mb < min_free_mb:
            raise PolicyViolationError(
                "INSUFFICIENT_DISK_SPACE",
                f"Insufficient disk space ({free_mb:.1f} MB free, requires at least {min_free_mb} MB).",
            )
        return True, round(free_mb, 1)

    def inspect_untrusted_text(self, text: str) -> Dict[str, object]:
        """Detect prompt-injection payloads inside untrusted webpage or document text."""
        matches = []
        for pat in INJECTION_PATTERNS:
            m = pat.search(text or "")
            if m:
                matches.append(m.group(0))
        return {
            "injection_detected": len(matches) > 0,
            "matched_patterns": matches,
            "sanitized_excerpt": f"[UNTRUSTED_DATA_ONLY] {(text or '')[:400]}",
        }
