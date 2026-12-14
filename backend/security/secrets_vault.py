from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Dict, Optional

from cryptography.fernet import Fernet

SECRET_PATTERNS = [
    re.compile(r"(gsk_[A-Za-z0-9]{16,})"),
    re.compile(r"(sk-[A-Za-z0-9_-]{16,})"),
    re.compile(r"(hf_[A-Za-z0-9]{16,})"),
    re.compile(r"(AIza[0-9A-Za-z_-]{20,})"),
    re.compile(r"(Bearer\s+[A-Za-z0-9._-]{16,})", re.IGNORECASE),
]


def redact_secrets(text: str) -> str:
    """Ensure API keys, bearer tokens, and secrets never appear in logs or model prompts."""
    out = str(text)
    for pat in SECRET_PATTERNS:
        out = pat.sub("[REDACTED_SECRET]", out)
    return out


class EncryptedSecretsVault:
    """
    Local encrypted secret store using Fernet symmetric encryption (with optional OS keyring integration).
    Secrets are NEVER stored in SQLite, UserPreference JSON, prompts, or plain-text logs.
    """

    def __init__(self, vault_dir: str | Path) -> None:
        self.vault_dir = Path(vault_dir)
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self._key_file = self.vault_dir / ".vault.key"
        self._store_file = self.vault_dir / "secrets.enc"
        self._fernet = Fernet(self._load_or_create_key())

    def _load_or_create_key(self) -> bytes:
        if self._key_file.exists():
            return self._key_file.read_bytes().strip()
        key = Fernet.generate_key()
        self._key_file.write_bytes(key)
        try:
            os.chmod(self._key_file, 0o600)
        except Exception:
            pass
        return key

    def _read_all(self) -> Dict[str, str]:
        if not self._store_file.exists():
            return {}
        raw = self._store_file.read_bytes()
        if not raw:
            return {}
        return json.loads(self._fernet.decrypt(raw).decode("utf-8"))

    def _write_all(self, data: Dict[str, str]) -> None:
        enc = self._fernet.encrypt(json.dumps(data).encode("utf-8"))
        self._store_file.write_bytes(enc)
        try:
            os.chmod(self._store_file, 0o600)
        except Exception:
            pass

    def set_secret(self, ref: str, value: str) -> None:
        data = self._read_all()
        data[ref] = value
        self._write_all(data)

    def get_secret(self, ref: str) -> Optional[str]:
        return self._read_all().get(ref)

    def delete_secret(self, ref: str) -> None:
        data = self._read_all()
        if ref in data:
            del data[ref]
            self._write_all(data)

    def list_refs(self) -> list[str]:
        return sorted(self._read_all().keys())
