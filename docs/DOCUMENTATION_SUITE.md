# Architecture, Security, Testing, Integrations, User Guide & Known Limitations

## Architecture (`ARCHITECTURE.md`)
The workspace separates concerns into explicit modules under `backend/`:
- `schemas.py` — Typed Pydantic v2 contracts for all 13 core entities and Appendix B tool schemas.
- `storage.py` & `migrations/001_initial_schema.sql` — Transactional SQLite WAL store with migration tracking.
- `security/secrets_vault.py` & `security/policy_engine.py` — Fernet encrypted vault, log redaction, path scoping, tool permission enforcement, prompt-injection detection, and Emergency Stop.
- `browser/browser_manager.py` — Real browser detection, isolated `--user-data-dir` profiles, native CDP session controller, semantic DOM observation, screenshots, and download verification.
- `desktop/desktop_service.py` — Application discovery, controlled launch, and Emergency Stop process termination.
- `engine/tool_registry.py` & `engine/task_engine.py` — Declarative tool/agent registry and durable interruptible DAG execution engine with checkpoint persistence and safe non-idempotent crash recovery.
- `models_gw/model_gateway.py` — Unified provider gateway with honest connector statuses and typed error categories (`RATE_LIMITED`, `INVALID_CREDENTIALS`, `MALFORMED_STRUCTURED_OUTPUT`, `PROVIDER_UNAVAILABLE`).
- `projects/project_service.py` & `quality/quality_service.py` — Structured `Projects/<Name>/` workspaces, SHA-256 checksums, atomic writes, backup-before-overwrite, FFmpeg processing, and evidence-backed `QualityCheck` verification.

## Security Model (`SECURITY.md`)
- Secrets are stored exclusively in `data/vault/secrets.enc` (Fernet-encrypted, `0600` permissions) and redacted from logs/audit trails.
- Browser cookies, passwords, and tokens are never extracted or passed to AI models.
- Webpage text is quarantined as `[UNTRUSTED_DATA_ONLY]` and scanned for prompt-injection patterns.
- All file operations validate paths against `approved_roots` and check minimum free disk space.
- High-risk tools require backend-enforced `ApprovalRequest` records; models cannot approve their own actions.

## Verification & Known Limitations (`TESTING.md`, `INTEGRATIONS.md`, `KNOWN_LIMITATIONS.md`)
- **Verified End-to-End:** Appendix A live vertical slice on real Chromium 156, all 20 Appendix C scenarios, FFmpeg transcode & `ffprobe` validation, SQLite crash recovery, and Desktop Emergency Stop (`22 PASSED, 0 FAILED`).
- **Known Limitations:**
  1. Electron binary packaging (`npm run package:win/mac/linux`) must be executed on the target desktop OS where `electron-builder` can download native Electron binaries.
  2. Live cloud LLM calls (Groq/OpenRouter) and local Ollama inference require the user's own API keys or running Ollama service; error paths were verified via `httpx.MockTransport`.
  3. OS-level visual UI Automation (Windows UIA / macOS Accessibility) beyond CLI/browser adapters is scaffolded as a foundation and must be verified per target OS and application.
  4. Consumer web AI services without official APIs or automation permission (such as Google Flow / Flow Music) require manual user sign-in and manual confirmation gates.

## Changelog (`CHANGELOG.md`)
- **v0.1.0 (2026-12-14):** Initial release implementing Stages 0–7 foundations, Appendix A live Chromium vertical slice, all 20 Appendix C verification scenarios, Electron shell, React/TypeScript workspace UI, and full documentation.
