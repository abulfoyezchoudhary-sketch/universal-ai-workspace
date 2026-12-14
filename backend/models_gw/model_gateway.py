from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from ..schemas import ModelDefinition, ModelProvider
from ..security.secrets_vault import EncryptedSecretsVault
from ..storage import WorkspaceStorage


class ModelGatewayError(RuntimeError):
    def __init__(self, category: str, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.category = category
        self.retryable = retryable


class ModelGateway:
    """
    Unified Model Gateway (Part 5):
    - Keeps API secrets in EncryptedSecretsVault (never in prompts/logs/SQLite)
    - Honest provider status tracking
    - Typed handling for rate limits (429), invalid credentials (401/403),
      malformed structured JSON, and unavailable providers
    """

    def __init__(self, storage: WorkspaceStorage, vault: EncryptedSecretsVault) -> None:
        self.storage = storage
        self.vault = vault
        self._seed_default_catalog()

    def _seed_default_catalog(self) -> None:
        if self.storage.list_providers():
            return
        defaults = [
            ModelProvider(
                provider_id="local_ollama",
                name="Local Ollama Runtime",
                adapter_type="ollama",
                base_url="http://127.0.0.1:11434/v1",
                capabilities=["text", "reasoning", "code", "structured_json"],
                privacy_policy="local",
                status="Ready but not yet tested",
            ),
            ModelProvider(
                provider_id="groq_cloud",
                name="Groq Open-Weight Inference",
                adapter_type="openai_compat",
                base_url="https://api.groq.com/openai/v1",
                auth_secret_ref="provider.groq.api_key",
                capabilities=["text", "reasoning", "code", "structured_json"],
                privacy_policy="external_cloud",
                status="Requires API credentials",
            ),
            ModelProvider(
                provider_id="openrouter_cloud",
                name="OpenRouter Multi-Model Gateway",
                adapter_type="openai_compat",
                base_url="https://openrouter.ai/api/v1",
                auth_secret_ref="provider.openrouter.api_key",
                capabilities=["text", "reasoning", "code", "structured_json"],
                privacy_policy="external_cloud",
                status="Requires API credentials",
            ),
            ModelProvider(
                provider_id="local_deterministic",
                name="Built-in Deterministic Planner (Offline Fallback)",
                adapter_type="local_deterministic",
                base_url="local://deterministic",
                capabilities=["structured_json", "planning"],
                privacy_policy="local",
                status="Connected and verified",
            ),
        ]
        for p in defaults:
            self.storage.upsert_provider(p)

        models = [
            ModelDefinition(
                model_id="local-ollama-qwen2.5",
                provider_id="local_ollama",
                name="qwen2.5:14b",
                license="Apache-2.0",
                openness="open_weight",
                modalities=["text", "reasoning", "code"],
                context_limit=32768,
                required_vram_gb=10.0,
                status="Ready but not yet tested",
            ),
            ModelDefinition(
                model_id="groq-llama-3.3-70b",
                provider_id="groq_cloud",
                name="llama-3.3-70b-versatile",
                license="Llama-3.3-Community",
                openness="open_weight",
                modalities=["text", "reasoning", "code"],
                context_limit=128000,
                status="Requires API credentials",
            ),
            ModelDefinition(
                model_id="openrouter-deepseek-r1",
                provider_id="openrouter_cloud",
                name="deepseek/deepseek-r1:free",
                license="MIT",
                openness="open_weight",
                modalities=["text", "reasoning", "code"],
                context_limit=64000,
                status="Requires API credentials",
            ),
            ModelDefinition(
                model_id="builtin-deterministic-v1",
                provider_id="local_deterministic",
                name="deterministic-planner-v1",
                license="MIT",
                openness="open_source",
                modalities=["planning", "structured_json"],
                context_limit=16384,
                status="Connected and verified",
            ),
        ]
        for m in models:
            self.storage.upsert_model(m)

    async def chat_completion(
        self,
        provider_id: str,
        model_name: str,
        messages: List[Dict[str, str]],
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> Dict[str, Any]:
        """Run a real chat completion against the chosen provider, or honest local planner fallback."""
        providers = {p.provider_id: p for p in self.storage.list_providers()}
        provider = providers.get(provider_id)
        if not provider:
            raise ModelGatewayError("PROVIDER_NOT_FOUND", f"Unknown provider: {provider_id}")

        if provider.adapter_type == "local_deterministic":
            last_user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
            return {
                "provider_id": provider.provider_id,
                "model": model_name or "deterministic-planner-v1",
                "reply": (
                    f"[Offline Deterministic Mode] Received: \"{last_user}\".\n\n"
                    "To get full LLM replies, open Model Manager and either:\n"
                    "• Start local Ollama (http://127.0.0.1:11434) and select Local Ollama Runtime, or\n"
                    "• Save a Groq or OpenRouter API key in the encrypted Secrets Vault.\n\n"
                    "You can also run live browser and desktop automation tasks right now from Browser Manager, Agent Workspace, or Computer Control."
                ),
            }

        headers = {"Content-Type": "application/json"}
        if provider.auth_secret_ref:
            secret = self.vault.get_secret(provider.auth_secret_ref)
            if not secret:
                provider.status = "Requires API credentials"
                self.storage.upsert_provider(provider)
                raise ModelGatewayError("INVALID_CREDENTIALS", f"Missing API key for {provider.name}. Add it in Model Manager.")
            headers["Authorization"] = f"Bearer {secret}"

        url = provider.base_url.rstrip("/") + "/chat/completions"
        payload = {"model": model_name, "messages": messages, "temperature": 0.4}

        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=30.0)
        try:
            resp = await client.post(url, headers=headers, json=payload)
        except Exception as exc:
            provider.status = "Temporarily unavailable"
            provider.last_error = str(exc)
            self.storage.upsert_provider(provider)
            raise ModelGatewayError("PROVIDER_UNAVAILABLE", f"{provider.name} is unreachable: {exc}", retryable=True) from exc
        finally:
            if owns_client:
                await client.aclose()

        if resp.status_code == 429:
            raise ModelGatewayError("RATE_LIMITED", "Provider returned HTTP 429 rate limit.", retryable=True)
        if resp.status_code in (401, 403):
            provider.status = "Requires API credentials"
            self.storage.upsert_provider(provider)
            raise ModelGatewayError("INVALID_CREDENTIALS", f"Provider rejected API credentials (HTTP {resp.status_code}).")
        if resp.status_code != 200:
            raise ModelGatewayError("PROVIDER_ERROR", f"Provider returned HTTP {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        reply = data["choices"][0]["message"]["content"]
        provider.status = "Connected and verified"
        provider.last_tested_at = datetime.now(timezone.utc).isoformat()
        provider.last_error = None
        self.storage.upsert_provider(provider)
        return {"provider_id": provider.provider_id, "model": model_name, "reply": reply}

    async def call_structured_json(
        self,
        provider: ModelProvider,
        model_name: str,
        messages: List[Dict[str, str]],
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> Dict[str, Any]:
        """Call a configured provider and validate structured JSON output."""
        if provider.adapter_type == "local_deterministic":
            return {"mode": "deterministic_local", "ok": True}

        headers = {"Content-Type": "application/json"}
        if provider.auth_secret_ref:
            secret = self.vault.get_secret(provider.auth_secret_ref)
            if not secret:
                provider.status = "Requires API credentials"
                self.storage.upsert_provider(provider)
                raise ModelGatewayError("INVALID_CREDENTIALS", f"Missing API key for {provider.name}.")
            headers["Authorization"] = f"Bearer {secret}"

        url = provider.base_url.rstrip("/") + "/chat/completions"
        payload = {"model": model_name, "messages": messages, "temperature": 0.2}

        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=20.0)
        try:
            resp = await client.post(url, headers=headers, json=payload)
        except Exception as exc:
            provider.status = "Temporarily unavailable"
            provider.last_error = str(exc)
            self.storage.upsert_provider(provider)
            raise ModelGatewayError("PROVIDER_UNAVAILABLE", f"Provider unreachable: {exc}", retryable=True) from exc
        finally:
            if owns_client:
                await client.aclose()

        if resp.status_code == 429:
            provider.status = "Temporarily unavailable"
            provider.last_error = "HTTP 429 Rate Limited"
            self.storage.upsert_provider(provider)
            raise ModelGatewayError("RATE_LIMITED", "Provider returned HTTP 429 rate limit.", retryable=True)

        if resp.status_code in (401, 403):
            provider.status = "Requires API credentials"
            provider.last_error = f"HTTP {resp.status_code} Unauthorized"
            self.storage.upsert_provider(provider)
            raise ModelGatewayError("INVALID_CREDENTIALS", f"Provider rejected API credentials (HTTP {resp.status_code}).")

        if resp.status_code >= 500:
            provider.status = "Temporarily unavailable"
            self.storage.upsert_provider(provider)
            raise ModelGatewayError("PROVIDER_UNAVAILABLE", f"Provider server error HTTP {resp.status_code}.", retryable=True)

        if resp.status_code != 200:
            raise ModelGatewayError("PROVIDER_ERROR", f"Unexpected HTTP {resp.status_code}: {resp.text[:160]}")

        try:
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            match = re.search(r"\{[\s\S]*\}", content)
            if not match:
                raise ValueError("No JSON object found in model output")
            parsed = json.loads(match.group(0))
            if not isinstance(parsed, dict):
                raise ValueError("Top-level structured output must be a JSON object")
        except Exception as exc:
            raise ModelGatewayError("MALFORMED_STRUCTURED_OUTPUT", f"Model returned malformed structured output: {exc}") from exc

        provider.status = "Connected and verified"
        provider.last_tested_at = datetime.now(timezone.utc).isoformat()
        provider.last_error = None
        self.storage.upsert_provider(provider)
        return parsed
